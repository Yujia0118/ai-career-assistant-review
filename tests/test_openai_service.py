"""Exercise the installed SDK, including serialization, without opening a socket."""

import json
import os
from decimal import Decimal
from types import SimpleNamespace

import httpx2
import pytest

from career_assistant import personal_workflow as workflow, pricing
from career_assistant.cli import main
from career_assistant.personal_documents import PersonalError

MARKER = "SYNTHETIC_PRIVATE_009"


@pytest.fixture
def sdk(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "environ", {"OPENAI_API_KEY": "synthetic-test-only"})
    monkeypatch.setattr("socket.socket.connect", lambda *a: pytest.fail("network prohibited"))
    monkeypatch.setattr("sqlite3.connect", lambda *a: pytest.fail("database prohibited"))
    monkeypatch.setattr(workflow, "date", SimpleNamespace(today=lambda: pricing.VERIFIED))
    from career_assistant.openai_service import OpenAIService

    sample = workflow.sample_materials()
    preview = workflow.prepare(sample, True, pricing.MODEL, pricing.BUDGET)
    simulated = workflow.prepare(sample, False, pricing.MODEL, pricing.BUDGET)
    content = workflow.SimulatedService().analyze(simulated).text
    result = {
        "id": "resp_synthetic", "object": "response", "model": pricing.MODEL,
        "status": "completed", "output": [{
            "id": "msg_synthetic", "type": "message", "status": "completed", "role": "assistant",
            "content": [{"type": "output_text", "text": content, "annotations": []}],
        }],
        "usage": {"input_tokens": 500, "output_tokens": 100, "total_tokens": 600},
    }
    state = SimpleNamespace(calls=[], timeouts=[], status=200, result=result, request=preview,
                            service=OpenAIService())

    def respond(request):
        state.calls.append(request)
        if state.status == "timeout":
            raise httpx2.ReadTimeout(MARKER, request=request)
        if state.status == "connection":
            raise httpx2.ConnectError(MARKER, request=request)
        return httpx2.Response(state.status, json=state.result)

    def transport(client, *args, **kwargs):
        state.timeouts.append(client.timeout.as_dict())
        return httpx2.MockTransport(respond)

    monkeypatch.setattr(httpx2.Client, "_init_transport", transport)
    return state


def test_sdk_wire_request(sdk):
    response = sdk.service.analyze(sdk.request)
    assert "input 500, output 100, total 600" in response.usage
    assert len(json.loads(response.text)["recommendations"]) == 2
    request, = sdk.calls
    assert request.extensions["timeout"]["read"] == 90
    assert str(request.url) == "https://api.openai.com/v1/responses"
    body = json.loads(request.content)
    assert body == json.loads(sdk.request.body)
    assert body["store"] is False and body["background"] is False
    assert body["model"] == "gpt-6.1-terra" and body["service_tier"] == "default"
    assert body["max_output_tokens"] == 6000
    assert body["prompt_cache_options"] == {"mode": "explicit"}
    schema = body["text"]["format"]
    assert schema["type"] == "json_schema" and schema["strict"]
    assert schema["schema"]["additionalProperties"] is False
    assert "decision" not in json.dumps(schema)


@pytest.mark.parametrize(("code", "expected"), [
    (400, "API request"), (401, "Authentication"), (403, "access"), (404, "access"),
    (429, "Rate limit"), (500, "API request"), ("timeout", "Timeout"), ("connection", "Connection"),
])
def test_errors_no_retry_or_raw_content(sdk, code, expected):
    sdk.status = code
    sdk.result = {"error": {"message": MARKER}}
    with pytest.raises(PersonalError, match=expected) as error:
        sdk.service.analyze(sdk.request)
    assert MARKER not in str(error.value)
    assert len(sdk.calls) == 1


def test_insufficient_quota(sdk):
    sdk.status = 429
    sdk.result = {"error": {"message": MARKER, "code": "insufficient_quota"}}
    with pytest.raises(PersonalError, match="quota"):
        sdk.service.analyze(sdk.request)
    assert len(sdk.calls) == 1


@pytest.mark.parametrize("problem", ["refusal", "incomplete", "invalid", "missing"])
def test_block_invalid_response(sdk, problem):
    if problem == "refusal":
        sdk.result["output"][0]["content"] = [{"type": "refusal", "refusal": MARKER}]
    elif problem == "incomplete":
        sdk.result["status"] = "incomplete"
    elif problem == "invalid":
        sdk.result["output"][0]["status"] = "incomplete"
    else:
        sdk.result["output"][0]["content"] = []
    with pytest.raises(PersonalError, match="total 600") as error:
        sdk.service.analyze(sdk.request)
    assert MARKER not in str(error.value)


def test_missing_usage(sdk):
    sdk.result.pop("usage")
    assert "unknown" in sdk.service.analyze(sdk.request).usage


@pytest.mark.parametrize("reasoning", [0, 60])
def test_reasoning_is_part_of_output(sdk, reasoning):
    sdk.result["usage"]["output_tokens_details"] = {"reasoning_tokens": reasoning}
    usage = sdk.service.analyze(sdk.request).usage
    assert "input 500, output 100, total 600" in usage
    assert f"Reasoning tokens (included in output): {reasoning}." in usage


def test_partial_usage_does_not_echo_invalid_fields(sdk):
    sdk.result["usage"] = {"input_tokens": 500, "output_tokens": -1,
                           "output_tokens_details": {"reasoning_tokens": MARKER}}
    usage = sdk.service.analyze(sdk.request).usage
    assert "input 500, output unknown, total unknown" in usage
    assert MARKER not in usage


def test_single_job_timeout_is_redacted_and_not_retried(sdk):
    sdk.status = "timeout"
    with pytest.raises(PersonalError) as error:
        sdk.service.analyze(sdk.request)
    assert "JOB | Timeout (read)" in str(error.value)
    assert MARKER not in str(error.value) and len(sdk.calls) == 1


def test_no_credential(sdk):
    os.environ.clear()
    with pytest.raises(PersonalError, match="not configured"):
        sdk.service.analyze(sdk.request)
    assert not sdk.calls


@pytest.mark.parametrize("reply", ["", "Y", "SIMULATE", "send", "C", "SEND"])
def test_live_declined(sdk, monkeypatch, reply):
    monkeypatch.setattr("builtins.input", lambda _: reply)
    assert main(["personal", "--demo", "--live"]) == 130
    assert not sdk.calls


def test_synthetic_live_path_with_fake_transport(sdk, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr("career_assistant.personal_cli.secrets.token_hex", lambda _: "abc123")
    replies = iter(["SEND abc123", "Y", "A", "U", "N"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    assert main(["personal", "--demo", "--live"]) == 0
    text = capsys.readouterr().out
    assert "Tokens: input 500" in text and "APPROVED REPLACEMENTS (1)" in text
    assert "synthetic-test-only" not in text
    assert len(sdk.calls) == 1 and not list(tmp_path.iterdir())


@pytest.mark.parametrize("options", [("--budget", "0.001"), ("--model", "unpriced")])
def test_no_call_or_fallback_when_blocked(sdk, monkeypatch, options):
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("unexpected authorization prompt"))
    assert main(["personal", "--demo", "--live", *options]) == 1
    assert not sdk.calls


def test_no_concurrent_call(sdk):
    from career_assistant.openai_service import _IN_FLIGHT

    with _IN_FLIGHT, pytest.raises(PersonalError, match="already"):
        sdk.service.analyze(sdk.request)
    assert not sdk.calls


def test_sdk_rewrite_cannot_reach_transport(sdk, monkeypatch):
    build = httpx2.Client.build_request

    def rewrite(self, *args, **kwargs):
        request = build(self, *args, **kwargs)
        request.url = httpx2.URL("https://example.invalid/changed")
        return request

    monkeypatch.setattr(httpx2.Client, "build_request", rewrite)
    with pytest.raises(PersonalError):
        sdk.service.analyze(sdk.request)
    assert not sdk.calls


def test_manual_retry_requires_new_approval(sdk, monkeypatch):
    challenges = iter(["010203", "040506"])
    monkeypatch.setattr("career_assistant.personal_cli.secrets.token_hex", lambda _: next(challenges))
    monkeypatch.setattr("builtins.input", lambda _: "SEND 010203")
    sdk.status = "timeout"
    assert main(["personal", "--demo", "--live"]) == 1
    assert main(["personal", "--demo", "--live"]) == 130
    assert len(sdk.calls) == 1


def test_document_to_sdk_to_export(sdk, monkeypatch, tmp_path, capsys):
    from docx import Document

    for name, sentence in (("base", "Built Python scripts."),
                           ("evidence", "Built Python scripts for CSV processing.")):
        doc = Document()
        doc.add_paragraph(sentence)
        doc.save(f"{name}.docx")
    text = sdk.result["output"][0]["content"][0]
    item = json.loads(text["text"])["recommendations"][1]
    item.update(target_id="R1-D1", evidence_ids=["R1-D1", "E1-D1"])
    text["text"] = json.dumps({"recommendations": [item], "no_change_reason": None})
    monkeypatch.setattr("career_assistant.personal_cli.secrets.token_hex", lambda _: "abcd12")
    answers = iter(["base.docx", "evidence.docx", "N", "P", "Data Analyst",
                    "Requires Python for CSV processing.", ".", "Y", "SEND abcd12",
                    "Y", "A", "SAVE abcd12"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert main(["personal", "--live"]) == 0
    request, = sdk.calls
    assert b"base.docx" not in request.content and b"evidence.docx" not in request.content
    saved, = (tmp_path / "output").glob("*.txt")
    assert "Replacement: Built Python scripts for CSV processing." in saved.read_text(encoding="utf-8")
    assert "APPROVED REPLACEMENTS (1)" in capsys.readouterr().out


def test_invalid_claim_is_never_offered(sdk, monkeypatch, capsys):
    text = sdk.result["output"][0]["content"][0]
    item = json.loads(text["text"])["recommendations"][0]
    item["replacement"] = "Led a team of 100 engineers."
    text["text"] = json.dumps({"recommendations": [item], "no_change_reason": None})
    monkeypatch.setattr("career_assistant.personal_cli.secrets.token_hex", lambda _: "abcd12")
    answers = iter(["SEND abcd12"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert main(["personal", "--demo", "--live"]) == 1
    captured = capsys.readouterr()
    assert "failed validation" in captured.err
    assert item["replacement"] not in captured.out


@pytest.fixture
def native(sdk, monkeypatch):
    from career_assistant import personal_requests as requests
    from career_assistant.personal_models import Extraction
    from career_assistant.session_demo import demo_sources

    monkeypatch.setattr(requests, "date", SimpleNamespace(today=lambda: pricing.VERIFIED))
    sources = demo_sources()
    approvals = []
    state = SimpleNamespace(count=30000, sources=sources, approvals=approvals, deny="", result=sdk.result)

    def authorize(request, snapshot, remaining):
        approvals.append(request)
        sdk.result = ({"object": "response.input_tokens", "input_tokens": state.count}
                      if request.stage == "count" else state.result)
        return request.stage != state.deny

    state.result["output"][0]["content"][0]["text"] = '{"coverage":[],"candidates":[]}'
    state.attempts = requests.Attempts(sdk.service, authorize, True, pricing.BUDGET, pricing.BUDGET)
    state.build = lambda: requests.extraction(state.sources, pricing.MODEL)
    state.run = lambda: state.attempts.run(lambda: state.build(), Extraction)
    return state


@pytest.fixture
def ten_pages(native):
    """Four synthetic native PDFs, with page numbers restarting in each file."""
    from io import BytesIO

    from pypdf import PdfReader, PdfWriter

    from career_assistant.personal_documents import read_material
    from career_assistant.personal_profile import build_profile
    from career_assistant.session_demo import EXAMPLES

    resume = native.sources[0]
    page = PdfReader(BytesIO(resume.raw)).pages[0]
    sources = [resume]
    for key in ("E1", "E2", "E3"):
        writer = PdfWriter()
        writer.add_metadata({"/Title": key})
        for _ in range(3):
            writer.add_page(page)
        data = BytesIO()
        writer.write(data)
        sources.append(read_material(data.getvalue(), ".pdf", key, native=True))
    native.sources = tuple(sources)
    native.count = 4336
    native.coverage = [
        dict(source=s.id, page=p, passage_id=None, status="read")
        for s in reversed(sources) for p in range(s.pages, 0, -1)
    ]
    native.candidates = [
        dict(source="E1", page=1, passage_id=None, quote=quote, fact=quote, project=project,
             actor="individual", kind="body", polarity="positive", checks=[])
        for quote, _, project, _ in EXAMPLES
    ]

    def profile():
        native.result["output"][0]["content"][0]["text"] = json.dumps(
            dict(coverage=native.coverage, candidates=native.candidates))
        return build_profile(native.sources, native.run())

    native.profile = profile
    return native


@pytest.mark.parametrize("case", ["canonical", "duplicate", "alias", "conflict", "unknown"])
def test_ten_page_references(ten_pages, case):
    data = ten_pages
    assert [s.pages for s in data.sources] == [1, 3, 3, 3] and len(data.coverage) == 10
    if case == "duplicate":
        data.coverage.append(data.coverage[8].copy())
    if case == "alias":
        data.coverage[8]["source"] = data.candidates[0]["source"] = "E1.pdf"
    if case == "conflict":
        data.coverage.append(dict(data.coverage[8], source="E1.pdf", status="truncated"))
        with pytest.raises(PersonalError, match="Coverage row 11: conflicting status"):
            data.profile()
        return
    if case == "unknown":
        data.coverage[8]["source"] = MARKER
        with pytest.raises(PersonalError, match="Coverage row 9: unknown source"):
            data.profile()
        return
    profile = data.profile()
    assert [item.id for item in profile.evidence] == ["E1-Q1", "E1-Q2"]
    assert all(item.candidate.source == "E1" and item.location == "page 1"
               and item.state == "pending" for item in profile.evidence)
    assert sum("no evidence returned" in w for w in profile.warnings) == 9
    if case == "duplicate":
        assert any("Coverage row 11: duplicate" in w for w in profile.warnings)
    if case == "alias":
        assert any("Coverage row 9: filename alias" in w for w in profile.warnings)
        assert any("Candidate row 1: filename alias" in w for w in profile.warnings)


def test_ten_page_map_on_wire(sdk, ten_pages):
    ten_pages.profile()
    count, extract = sdk.calls
    shared, body = [json.loads(r.content) for r in sdk.calls]
    assert [json.loads(r.body) for r in ten_pages.approvals] == [shared, body]
    assert set(shared) == {"instructions", "input", "model", "text"}
    assert shared == {key: body[key] for key in shared} == json.loads(ten_pages.build().shared)
    assert shared["text"]["format"]["strict"] is True
    assert body["max_output_tokens"] == 25_000
    assert [r.extensions["timeout"]["read"] for r in (count, extract)] == [90, 300]
    assert ten_pages.attempts.limit == pricing.BUDGET == Decimal("0.50")
    assert ten_pages.attempts.remaining == Decimal("0.370664")
    instructions = shared["instructions"]
    assert "exactly one coverage row" in instructions and "in EACH file" in instructions
    mapping = json.loads(instructions.splitlines()[-1])
    assert mapping == [
        {"source": s.id, "filename": s.id + ".pdf", "page_range": [1, s.pages],
         "expected_rows": s.pages} for s in ten_pages.sources]
    assert [p["filename"] for p in shared["input"][0]["content"]] == [m["filename"] for m in mapping]


@pytest.mark.parametrize("field,value,cause", [
    ("source", "e1.pdf", "unknown source"),
    ("source", "E1.pdf ", "unknown source"),
    ("source", MARKER + "/E1.pdf", "unknown source"),
    ("source", None, "invalid or missing source"),
    ("page", 0, "expected page 1-3 for E1"),
    ("page", 4, "expected page 1-3 for E1"),
    ("page", None, "expected page 1-3 for E1"),
    ("page", True, "invalid or missing page"),
    ("page", "1", "invalid or missing page"),
    ("passage_id", MARKER, "PDF passage_id must be null for E1"),
])
@pytest.mark.parametrize("kind", ["Coverage", "Candidate"])
def test_bad_native_reference_fails_closed(sdk, ten_pages, kind, field, value, cause):
    rows = ten_pages.coverage if kind == "Coverage" else ten_pages.candidates
    original = next(row for row in rows if row["source"] == "E1" and row["page"] == 1)
    rows.append(dict(original, **{field: value}))
    with pytest.raises(PersonalError) as error:
        ten_pages.profile()
    assert str(error.value) == f"{kind} row {len(rows)}: {cause}."
    assert len(sdk.calls) == 2


def test_duplicate_alias_does_not_merge_candidates_or_hide_conflicts(ten_pages):
    ten_pages.coverage.append(dict(ten_pages.coverage[8], source="E1.pdf"))
    fact = ten_pages.candidates[0]
    ten_pages.candidates.extend([fact.copy() for _ in range(10)])
    ten_pages.candidates.append(dict(fact, source="E1.pdf", polarity="negative",
                                     fact="I did not build Python scripts for inventory."))
    profile = ten_pages.profile()
    assert len(profile.evidence) == 13
    assert profile.conflicting_ids() == {f"E1-Q{i}" for i in range(1, 14) if i != 2}
    assert sum("filename alias" in w for w in profile.warnings) == 2
    assert any("duplicate" in w for w in profile.warnings)


@pytest.mark.parametrize("status", [None, "omitted", "truncated", "unreadable"])
def test_uncovered_page_cannot_supply_evidence(ten_pages, status):
    if status is None:
        ten_pages.coverage.pop(8)
    else:
        ten_pages.coverage[8]["status"] = status
    ten_pages.candidates[0]["source"] = "E1.pdf"
    ten_pages.candidates[1]["source"] = "E2"
    profile = ten_pages.profile()
    assert [e.id for e in profile.evidence] == ["E2-Q2"]
    assert any("E1 1" in w and (status or "missing coverage") in w for w in profile.warnings)


@pytest.mark.parametrize("problem,expected", [
    ("local_name", "Coverage row 9: unknown source."),
    ("conflict", "Coverage row 11: conflicting status"),
    ("candidate", "Candidate row 2: unknown source."),
    ("refusal", "Model refused the analysis."),
])
def test_ten_page_session_stops_safely(sdk, ten_pages, monkeypatch, tmp_path, capsys, caplog,
                                       problem, expected):
    from hashlib import sha256

    from career_assistant import personal_session

    names = [f"local-{i}.pdf" for i in range(4)]
    answers = ["N"]
    for name, source in zip(names, ten_pages.sources, strict=True):
        (tmp_path / name).write_bytes(source.raw)
        answers.extend([name, "N", "Y" if name != names[-1] else "N"])
    if problem == "local_name":
        ten_pages.coverage[8]["source"] = names[1]
    elif problem == "conflict":
        ten_pages.coverage.append(dict(ten_pages.coverage[8], status="omitted"))
    elif problem == "candidate":
        ten_pages.candidates[1]["source"] = MARKER
    content = sdk.result["output"][0]["content"]
    if problem == "refusal":
        content[:] = [{"type": "refusal", "refusal": MARKER}]
    else:
        content[0]["text"] = json.dumps(dict(coverage=ten_pages.coverage, candidates=ten_pages.candidates))
    sdk.result["usage"] = {"input_tokens": 4336, "output_tokens": 8339, "total_tokens": 12675,
                           "output_tokens_details": {"reasoning_tokens": 100}}

    def respond(request):
        sdk.calls.append(request)
        if request.url.path.endswith("/input_tokens"):
            return httpx2.Response(200, json={"object": "response.input_tokens", "input_tokens": 4336})
        return httpx2.Response(200, json=sdk.result)

    previews, shown = [], []

    def answer(prompt):
        if answers:
            return answers.pop(0)
        action = "COUNT abc123" if not shown else "SEND abc123"
        assert action in prompt and len(shown) < 2
        if "SHOW" in prompt:
            previews.append(capsys.readouterr().out)
            return "SHOW"
        shown.append(capsys.readouterr().out.strip())
        return action

    monkeypatch.setattr(httpx2.Client, "_init_transport", lambda *a, **kw: httpx2.MockTransport(respond))
    monkeypatch.setattr(personal_session.secrets, "token_hex", lambda _: "abc123")
    monkeypatch.setattr("builtins.input", answer)
    assert main(["personal", "--session", "--live"]) == 1
    assert [r.url.path for r in sdk.calls] == ["/v1/responses/input_tokens", "/v1/responses"]
    for preview, body, request in zip(previews, shown, sdk.calls, strict=True):
        assert sha256(body.encode()).hexdigest() in preview
        assert json.loads(body) == json.loads(request.content)
        assert "Source map" in preview and "attempt budget USD 0.50 | session remaining USD 0.50" in preview
        assert not any(name in body for name in names)
    captured = capsys.readouterr()
    assert f"Stopped: {expected}" in captured.err
    diagnostics = captured.err + captured.out + caplog.text
    assert "input 4336, output 8339, total 12675" in diagnostics
    assert "Reasoning tokens (included in output): 100" in diagnostics
    assert not any(value in diagnostics for value in (
        *names, MARKER, "synthetic-test-only", "Source map", "file_data", "Built Python",
        "SESSION PROFILE", "JOB 1"))
    assert {p.name for p in tmp_path.iterdir()} == set(names)


def test_native_sdk_exact_count_and_generation(sdk, native):
    import base64

    native.run()
    count, generate = sdk.calls
    assert count.extensions["timeout"] == {"connect": 90, "read": 90, "write": 90, "pool": 90}
    assert generate.extensions["timeout"] == {"connect": 90, "read": 300, "write": 90, "pool": 90}
    assert sdk.timeouts == [count.extensions["timeout"], generate.extensions["timeout"]]
    assert [str(req.url) for req in sdk.calls] == [
        "https://api.openai.com/v1/responses/input_tokens", "https://api.openai.com/v1/responses"]
    shared, body = [json.loads(req.content) for req in sdk.calls]
    assert set(shared) == {"instructions", "model", "input", "text"}
    assert shared == {key: body[key] for key in shared}
    assert shared["text"]["format"]["strict"] is True
    assert body["store"] is body["background"] is False
    assert "max_output_tokens" not in shared
    assert body["max_output_tokens"] == 25_000
    assert body["prompt_cache_options"] == {"mode": "explicit"}
    pdf, story = shared["input"][0]["content"]
    assert pdf["filename"] == "R1.pdf" and pdf["detail"] == "high"
    assert base64.b64decode(pdf["file_data"].split(",")[1]) == native.sources[0].raw
    assert "E1-L1" in story["text"]
    instructions = shared["instructions"]
    assert json.loads(instructions.splitlines()[-1])[1] == {
        "source": "E1", "type": "text", "expected_rows": 2}
    for part in native.sources[1].passages:
        assert part.id not in instructions and part.text not in instructions
    assert [json.loads(req.body) for req in native.approvals] == [shared, body]
    assert native.approvals[0].quote.estimated == 0
    assert str(native.approvals[1].quote.estimated) == "0.155"
    assert native.attempts.remaining == Decimal("0.345")


@pytest.mark.parametrize("stage", ["count", "extract"])
@pytest.mark.parametrize("change", ["endpoint", "detail", "instructions", "schema"])
def test_native_rewrite_rejected_before_transport(sdk, native, monkeypatch, stage, change):
    build = httpx2.Client.build_request

    def rewrite(*args, **kwargs):
        request = build(*args, **kwargs)
        counting = request.url.path.endswith("input_tokens")
        if counting != (stage == "count"):
            return request
        if change == "endpoint":
            path = "/v1/responses" if counting else "/v1/responses/input_tokens"
            request.url = httpx2.URL("https://api.openai.com" + path)
        else:
            body = json.loads(request.content)
            if change == "detail":
                body["input"][0]["content"][0]["detail"] = "low"
            elif change == "schema":
                body["text"]["format"]["strict"] = 1
            else:
                body["instructions"] = "rewritten"
            request._content = json.dumps(body).encode()
        return request

    monkeypatch.setattr(httpx2.Client, "build_request", rewrite)
    with pytest.raises(PersonalError, match="blocked"):
        native.run()
    assert len(sdk.calls) == (0 if stage == "count" else 1)


@pytest.mark.parametrize("deny,expected", [("count", 0), ("extract", 1)])
def test_native_separate_consent(sdk, native, deny, expected):
    native.deny = deny
    with pytest.raises(PersonalError, match="cancelled"):
        native.run()
    assert len(sdk.calls) == expected
    assert native.attempts.remaining == pricing.BUDGET


@pytest.mark.parametrize("count", [0, -1, 272001, 100000])
def test_native_unknown_or_over_budget(sdk, native, count):
    native.count = count
    native.attempts.remaining = Decimal("0.165")
    with pytest.raises(PersonalError):
        native.run()
    assert len(sdk.calls) == len(native.approvals) == 1


@pytest.mark.parametrize("limit", ["limit", "remaining"])
@pytest.mark.parametrize("amount,expected", [("0.08", 0), ("0.125", 0), ("0.129335", 1)])
def test_extraction_budget_before_and_after_count(sdk, native, limit, amount, expected):
    native.count = 4336
    setattr(native.attempts, limit, Decimal(amount))
    before = native.attempts.remaining
    with pytest.raises(PersonalError, match="exceeds"):
        native.run()
    assert len(sdk.calls) == expected
    assert [r.stage for r in native.approvals] == ["count"] * expected
    assert native.attempts.remaining == before


def test_extraction_exact_budget(sdk, native):
    native.count = 4336
    native.attempts.remaining = Decimal("0.129336")
    native.run()
    assert len(sdk.calls) == 2
    assert native.approvals[1].quote.estimated == Decimal("0.129336")
    assert native.attempts.remaining == 0


@pytest.mark.parametrize("stage", ["count", "extract"])
def test_changed_source_invalidates_native_attempt(sdk, native, tmp_path, stage):
    from career_assistant.personal_documents import extract

    path = tmp_path / "private-name.pdf"
    path.write_bytes(native.sources[0].raw)
    native.sources = (extract(path, "R1", native=True),)
    authorize = native.attempts.authorize

    def change(request, snapshot, remaining):
        if request.stage == stage:
            path.write_bytes(b"changed")
        return authorize(request, snapshot, remaining)

    native.attempts.authorize = change
    with pytest.raises(PersonalError, match="changed"):
        native.run()
    assert len(sdk.calls) == (0 if stage == "count" else 1)
    assert all(b"private-name" not in req.content for req in sdk.calls)


def test_count_cannot_survive_revision_or_retry(sdk, native):
    from dataclasses import replace

    authorize = native.attempts.authorize

    def change(request, snapshot, remaining):
        if request.stage == "extract":
            native.build = lambda: replace(snapshot, revision=1)
        return authorize(request, snapshot, remaining)

    native.attempts.authorize = change
    with pytest.raises(PersonalError, match="revision"):
        native.run()
    native.attempts.authorize = authorize
    native.run()
    assert [r.url.path for r in sdk.calls] == [
        "/v1/responses/input_tokens", "/v1/responses/input_tokens", "/v1/responses"]
    assert [r.stage for r in native.approvals] == ["count", "extract", "count", "extract"]


def test_count_timeout_does_not_retry(sdk, native):
    sdk.status = "timeout"
    with pytest.raises(PersonalError, match="Timeout") as error:
        native.run()
    assert "COUNT | Timeout (read)" in str(error.value)
    assert len(sdk.calls) == len(native.approvals) == 1


@pytest.mark.parametrize("failure", ["timeout", "max_output_tokens"])
def test_failed_extraction_keeps_reservation(sdk, native, failure):
    native.count = 4336
    authorize = native.attempts.authorize

    def fail_generation(request, snapshot, remaining):
        if request.stage == "extract":
            if failure == "timeout":
                sdk.status = "timeout"
            else:
                native.result.update(status="incomplete", incomplete_details={"reason": failure})
        return authorize(request, snapshot, remaining)

    native.attempts.authorize = fail_generation
    with pytest.raises(PersonalError, match="Timeout" if failure == "timeout" else failure):
        native.run()
    assert native.attempts.remaining == Decimal("0.370664")
    assert [r.stage for r in native.approvals] == ["count", "extract"]
    assert len(sdk.calls) == 2


@pytest.mark.parametrize("failure,expected", [
    (httpx2.ReadTimeout, "Timeout (read)"),
    (httpx2.ConnectTimeout, "Timeout (connect)"),
    (httpx2.WriteTimeout, "Timeout (write)"),
    (httpx2.PoolTimeout, "Timeout (pool)"),
    (httpx2.TimeoutException, "Timeout (unknown)"),
    ("max_output_tokens", "Reason: max_output_tokens"),
    (MARKER, "Reason: unknown"),
    ("missing", "Unexpected response"),
    ("blank", "Missing structured result"),
    ("partial_json", "Invalid structured response"),
])
def test_session_extraction_failure_stops_before_profile(
        sdk, monkeypatch, capsys, caplog, tmp_path, failure, expected):
    from career_assistant import openai_service, personal_requests, personal_session

    monkeypatch.setattr(personal_requests, "date", SimpleNamespace(today=lambda: pricing.VERIFIED))
    ticks = iter([0.0, 0.25, 10.0, 313.75])
    monkeypatch.setattr(openai_service, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(personal_session, "build_profile", lambda *_: pytest.fail("unexpected profile"))
    monkeypatch.setattr(personal_session.secrets, "token_hex", lambda _: "abc123")
    previews = []

    def approve(prompt):
        previews.append(capsys.readouterr().out)
        if "COUNT abc123" in prompt:
            return "COUNT abc123"
        assert "SEND abc123" in prompt
        return "SEND abc123"

    def respond(request):
        sdk.calls.append(request)
        if request.url.path == "/v1/responses/input_tokens":
            return httpx2.Response(200, json={"object": "response.input_tokens", "input_tokens": 4336})
        if isinstance(failure, type):
            # The generic timeout contains a misleading word to exercise typed classification.
            raise failure(f"read {MARKER}", request=request)
        result = sdk.result
        result["usage"] = {"input_tokens": 4336, "output_tokens": 25000, "total_tokens": 29336,
                           "output_tokens_details": {"reasoning_tokens": 1200}}
        if failure == "missing":
            result.pop("output")
        elif failure in ("blank", "partial_json"):
            result["output"][0]["content"][0]["text"] = " " if failure == "blank" else '{"coverage":['
        else:
            # Even syntactically valid output from an incomplete response must be discarded.
            result.update(status="incomplete", incomplete_details={"reason": failure})
            result["output"][0]["content"][0]["text"] = '{"coverage":[],"candidates":[]}'
        return httpx2.Response(200, json=result, headers={"X-Test": MARKER})

    monkeypatch.setattr("builtins.input", approve)
    monkeypatch.setattr(httpx2.Client, "_init_transport", lambda *a, **kw: httpx2.MockTransport(respond))
    assert main(["personal", "--session", "--demo", "--live"]) == 1
    count, extract = previews
    assert "Read timeout: 90 seconds of network read inactivity" in count
    assert "Read timeout: 300 seconds of network read inactivity" in extract
    assert "No total request deadline" in extract
    assert "Output cap 25000. Estimate USD 0.129336" in extract
    assert [r.url.path for r in sdk.calls] == ["/v1/responses/input_tokens", "/v1/responses"]
    captured = capsys.readouterr()
    diagnostics = captured.err + captured.out + caplog.text
    assert expected in diagnostics
    assert not any(value in diagnostics for value in
                   (MARKER, "synthetic-test-only", "file_data", "Authorization", "Built Python", "SESSION PROFILE"))
    if isinstance(failure, type):
        assert f"EXTRACT | {expected} after 303.75s" in diagnostics
        assert "Token usage: unknown" in diagnostics and "may still be billed" in diagnostics
        assert "Incomplete response" not in diagnostics
    else:
        assert "input 4336, output 25000, total 29336" in diagnostics
        assert "Reasoning tokens (included in output): 1200" in diagnostics
        if failure in ("max_output_tokens", MARKER):
            assert "EXTRACT | Incomplete response after 303.75s" in diagnostics
            assert "may still be billed" in diagnostics and "Timeout" not in diagnostics
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("complex_layout,route", [(False, "N"), (True, "N"), (True, "L")])
def test_session_files_through_installed_sdk(sdk, monkeypatch, tmp_path, capsys, complex_layout, route):
    """All four transmissions hit only the fake transport, including PDF counting."""
    from career_assistant import personal_requests
    from career_assistant.session_demo import demo_sources, SessionSimulation

    monkeypatch.setattr(personal_requests, "date", SimpleNamespace(today=lambda: pricing.VERIFIED))
    resume, story = demo_sources(complex_layout=complex_layout)
    files = {"private.pdf": resume.raw, "notes.txt": story.raw,
             "one.txt": b"Inventory CSV?", "two.txt": b"SQL reports!"}
    for name, raw in files.items():
        (tmp_path / name).write_bytes(raw)

    def respond(request):
        sdk.calls.append(request)
        if len(sdk.calls) == 1:
            return httpx2.Response(200, json={"object": "response.input_tokens", "input_tokens": 30000})
        stage = "extract" if len(sdk.calls) == 2 else "job"
        fake = workflow.Request(request.content.decode(), sdk.request.quote, False, stage)
        text = SessionSimulation().analyze(fake).text
        sdk.result["output"][0]["content"][0]["text"] = text
        return httpx2.Response(200, json=sdk.result)

    monkeypatch.setattr(httpx2.Client, "_init_transport", lambda *a, **kw: httpx2.MockTransport(respond))
    codes = iter(["000001", "000002", "000003", "000004", "000005"])
    monkeypatch.setattr("career_assistant.personal_session.secrets.token_hex", lambda _: next(codes))
    answers = iter(["N", "private.pdf", route, *(["Y"] if route == "L" else []),
                    "Y", "notes.txt", "Y", "N", "COUNT 000001", "SEND 000002",
                    "Y", "Y", "Y", "J", "F", "one.txt", "", "SEND 000003", "Y", "A",
                    "SAVE 000004", "N", "F", "two.txt", "", "SEND 000005", "Y", "R", "X"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert main(["personal", "--session", "--live"]) == 0
    out = capsys.readouterr().out
    assert "Decision: accept" in out and "Decision: reject" in out
    assert [r.url.path for r in sdk.calls] == ["/v1/responses/input_tokens"] + ["/v1/responses"] * 3
    for i, request in enumerate(sdk.calls):
        assert request.extensions["timeout"] == {
            "connect": 90, "read": 300 if i == 1 else 90, "write": 90, "pool": 90}
        if i >= 2:
            assert json.loads(request.content)["max_output_tokens"] == 6000
        assert (b"file_data" in request.content) == (i < 2)
        assert (b"Inventory CSV?" in request.content) == (i == 2)
        assert (b"SQL reports!" in request.content) == (i == 3)
        assert not any(name.encode() in request.content for name in files)
    output, = (tmp_path / "output").glob("*.txt")
    assert b"CSV validation" in output.read_bytes() and b"SQL" not in output.read_bytes()
    assert all((tmp_path / name).read_bytes() == raw for name, raw in files.items())
