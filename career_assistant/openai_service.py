"""Single foreground Responses API call. Instantiate the client only after consent."""

import json
import os
from threading import Lock
from time import monotonic

import httpx2
import openai

from .personal_documents import PersonalError
from .personal_models import Response
from .personal_workflow import DEFAULT_TIMEOUT, Request

BASE_URL = "https://api.openai.com/v1"
_IN_FLIGHT = Lock()


def _timeout_kind(error: BaseException) -> str:
    # The SDK chains its transport error. Never inspect messages or request data.
    kinds = {httpx2.ReadTimeout: "read", httpx2.ConnectTimeout: "connect",
             httpx2.WriteTimeout: "write", httpx2.PoolTimeout: "pool"}
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        for kind, name in kinds.items():
            if isinstance(error, kind):
                return name
        error = error.__cause__
    return "unknown"


def _usage(response) -> str:
    usage = getattr(response, "usage", None)
    if usage is None:
        return "Token usage: unknown."

    def tokens(value):
        return value if type(value) is int and value >= 0 else "unknown"

    values = [tokens(getattr(usage, name, None)) for name in ("input_tokens", "output_tokens", "total_tokens")]
    details = getattr(usage, "output_tokens_details", None)
    reasoning = tokens(getattr(details, "reasoning_tokens", None))
    return (f"Tokens: input {values[0]}, output {values[1]}, total {values[2]}. "
            f"Reasoning tokens (included in output): {reasoning}.")


def _read_result(response, stage: str, elapsed: float) -> Response:
    if stage == "count":
        if (response.object != "response.input_tokens" or type(response.input_tokens) is not int
                or response.input_tokens <= 0):
            raise PersonalError("Invalid input count. No generation authorized.")
        return Response(str(response.input_tokens), f"Counted {response.input_tokens} input tokens.")

    usage = _usage(response)
    details = getattr(response, "incomplete_details", None)
    if response.status == "incomplete" or details is not None:
        reason = getattr(details, "reason", None)
        if reason not in ("max_output_tokens", "content_filter", "max_messages", "steered",
                          "reasoning_deadline_exceeded"):
            reason = "unknown"
        raise PersonalError(f"{stage.upper()} | Incomplete response after {elapsed:.2f}s. "
                            f"Reason: {reason}. {usage} The attempt may still be billed. "
                            "A retry needs fresh authorization.")
    if response.status != "completed" or response.error:
        raise PersonalError(f"Failed response. {usage}")
    messages = [item for item in (getattr(response, "output", None) or []) if item.type != "reasoning"]
    if (len(messages) != 1 or messages[0].type != "message" or messages[0].role != "assistant"
            or messages[0].status != "completed"):
        raise PersonalError(f"Unexpected response. {usage}")
    content = getattr(messages[0], "content", None) or []
    if any(part.type == "refusal" for part in content):
        raise PersonalError(f"Model refused the analysis. {usage}")
    if (len(content) != 1 or content[0].type != "output_text"
            or not isinstance(getattr(content[0], "text", None), str) or not content[0].text.strip()):
        raise PersonalError(f"Missing structured result. {usage}")
    return Response(content[0].text, usage)


class OpenAIService:
    def analyze(self, data: Request) -> Response:
        if not data.live:
            raise PersonalError("Live service cannot process a simulation.")
        if not _IN_FLIGHT.acquire(blocking=False):
            raise PersonalError("An analysis is already in progress.")
        started = monotonic()
        try:
            response = self._send(data)
            return _read_result(response, data.stage, monotonic() - started)
        except (openai.APITimeoutError, httpx2.TimeoutException) as exc:
            message = (f"{data.stage.upper()} | Timeout ({_timeout_kind(exc)}) after "
                       f"{monotonic() - started:.2f}s. The attempt may still be billed.")
        except openai.APIConnectionError:
            message = "Connection failed or request blocked. Check the request before retrying."
        except openai.RateLimitError as exc:
            message = "Insufficient quota." if exc.code == "insufficient_quota" else "Rate limit reached."
        except openai.AuthenticationError:
            message = "Authentication failed. Check the local API key."
        except (openai.PermissionDeniedError, openai.NotFoundError):
            message = "Model or project access unavailable. No fallback attempted."
        except openai.APIError:
            message = "OpenAI API request failed. Check model, configuration and service status."
        except (TypeError, AttributeError, ValueError):
            message = "Invalid response or incompatible SDK."
        finally:
            _IN_FLIGHT.release()
        # Provider exception bodies may echo prompts, documents or credentials.
        raise PersonalError(f"{message} Token usage: unknown. A retry needs fresh authorization.") from None

    def _send(self, data: Request):
        key = os.getenv("OPENAI_API_KEY")
        if not key or not key.strip():
            raise PersonalError("OPENAI_API_KEY is not configured. Nothing sent.")
        payload = json.loads(data.body)
        attempted = False

        def verify_outgoing(request: httpx2.Request) -> None:
            nonlocal attempted
            # Refuse SDK rewrites, redirects and replays before the transport sees any data.
            if (attempted or request.method != "POST" or str(request.url) != BASE_URL + data.endpoint
                    or json.dumps(json.loads(request.content), sort_keys=True)
                    != json.dumps(payload, sort_keys=True)):
                raise PersonalError("Unexpected request or retry blocked.")
            attempted = True

        timeout = httpx2.Timeout(DEFAULT_TIMEOUT, read=data.read_timeout)
        with httpx2.Client(timeout=timeout, follow_redirects=False, trust_env=False,
                           event_hooks={"request": [verify_outgoing]}) as http:
            with openai.OpenAI(api_key=key, base_url=BASE_URL, timeout=timeout,
                               max_retries=0, http_client=http) as client:
                if data.stage == "count":
                    return client.responses.input_tokens.count(**payload)
                return client.responses.create(**payload)
