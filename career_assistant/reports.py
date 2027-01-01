"""Render a reproducible approved change and publish it without replacing files."""

import re
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .documents import check_target
from .models import AnalysisResult, InputSnapshot, ResumePassage
from .validation import index_evidence, validate_references


def render_report(run_id: int, snapshot: InputSnapshot, result: AnalysisResult) -> bytes:
    edit = result.suggestion
    if edit is None:
        raise ValueError("No replacement to report.")
    sources = index_evidence(snapshot.data)
    validate_references(result, sources)
    check_target(snapshot, result)
    target = next(loc for loc in snapshot.locations if loc.passage_id == edit.target_id)
    lines = [
        "AI CAREER ASSISTANT | OFFLINE MOCK DEMO", "",
        f"Run ID: {run_id}", "Review decision: ACCEPT", "Factual confirmation: YES", "",
        "TARGET", f"{target.section} / {edit.target_id}", "",
        "ORIGINAL TEXT", edit.original_text, "",
        "APPROVED REPLACEMENT", edit.suggested_text, "",
        "REASON", edit.reason, "", "SUPPORTING EVIDENCE",
    ]
    for key in edit.evidence_ids:
        source = sources[key]
        label = "Resume" if isinstance(source, ResumePassage) else "Confirmed fact"
        lines.append(f"[{key}] {label} | {source.text}")
    lines.extend([
        "", "SOURCE INTEGRITY", f"Original resume SHA-256: {snapshot.resume_sha256}", "",
        "This report records an approved mock suggestion.",
        "The application did not edit the original resume.", "",
    ])
    return "\n".join(lines).encode("utf-8")


def report_name(run_id: int) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return f"report_{run_id}_{stamp}_{uuid4().hex[:8]}.txt"


def report_path(run_id: int, name: str) -> Path:
    if not re.fullmatch(rf"report_{run_id}_[0-9]{{8}}_[0-9]{{6}}_[0-9a-f]{{8}}\.txt", name):
        raise ValueError("Invalid report path or run ID.")
    return _output_path(name)


def _output_path(name: str) -> Path:
    path = Path.cwd().resolve() / "output" / name
    if path.resolve() != path or path.is_symlink() or path.parent.is_junction():
        raise ValueError("Refusing a redirected report path.")
    return path


def verify_report(run_id: int, name: str, expected: bytes, digest: str) -> None:
    path = report_path(run_id, name)
    if sha256(expected).hexdigest() != digest or not path.is_file():
        raise ValueError("Missing report or unexpected report identity.")
    with path.open("rb") as stream:
        if stream.read(len(expected) + 1) != expected:
            raise ValueError("Report content does not match this run.")


def write_report(run_id: int, name: str, content: bytes) -> None:
    path = report_path(run_id, name)
    _write_new(path, content)
    verify_report(run_id, name, content, sha256(content).hexdigest())


def _write_new(path: Path, content: bytes) -> None:
    try:
        path.parent.mkdir(exist_ok=True)
    except FileExistsError as exc:
        raise ValueError("The output directory is blocked by an existing file.") from exc
    # Exclusive creation also protects against collisions after the path check.
    with path.open("xb") as stream:
        stream.write(content)


def write_approved_text(text: str) -> str:
    """Publish only a separately authorized list, without a Mock history record."""
    content = (text + "\n").encode("utf-8")
    for _ in range(5):
        name = f"approved_{uuid4().hex}.txt"
        path = _output_path(name)
        try:
            _write_new(path, content)
        except FileExistsError:
            continue
        with _output_path(name).open("rb") as stream:
            if stream.read(len(content) + 1) != content:
                raise ValueError("Export verification failed.")
        return name
    raise ValueError("Unable to reserve an export name.")
