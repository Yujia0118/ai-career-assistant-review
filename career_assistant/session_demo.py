"""Synthetic fixtures for the session CLI. This service never opens a connection."""

import base64
import json
from io import BytesIO

from .personal_documents import PersonalError, read_material
from .personal_models import Response
from .personal_workflow import Request

JOBS = (
    "Data Engineer\nBuild CSV validation pipelines with Python.",
    "Reporting Analyst\nCreate weekly sales reports using SQL.",
)
# Original, supported replacement, project, JD excerpt.
EXAMPLES = (
    ("Built Python scripts for inventory.", "Built Python scripts for inventory CSV validation.",
     "Inventory", "CSV"),
    ("Created sales reports.", "Created weekly sales reports using SQL.", "Sales", "SQL"),
)


def demo_sources(*, complex_layout=False):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
    stream = DecodedStreamObject()
    separator = " 310 0 Td " if complex_layout else " 0 -24 Td "
    lines = separator.join(f"({old}) Tj" for old, *_ in EXAMPLES)
    stream.set_data(f"BT /F1 12 Tf 40 720 Td {lines} ET".encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    buffer = BytesIO()
    writer.write(buffer)
    stories = "\n".join(row[1] for row in EXAMPLES).encode()
    return (read_material(buffer.getvalue(), ".pdf", "R1", native=True),
            read_material(stories, ".txt", "E1"))


def _extract(content):
    coverage, candidates = [], []
    for part in content:
        if part["type"] == "input_file":
            key = part["filename"].removesuffix(".pdf")
            raw = base64.b64decode(part["file_data"].split(",")[1])
            # Only recognize exact synthetic PDF bytes. Never route native input
            # back through the layout extractor or pretend to understand arbitrary files.
            if not any(raw == demo_sources(complex_layout=layout)[0].raw for layout in (False, True)):
                raise PersonalError("Unknown simulated PDF. Use the built-in session demo.")
            passages = [(1, None, row[0]) for row in EXAMPLES]
        else:
            data = json.loads(part["text"])
            key = data["source"]
            passages = [(None, pid, text) for pid, text in data["passages"].items()]
        for page, pid, quote in passages:
            ref = dict(source=key, page=page, passage_id=pid)
            entry = dict(**ref, status="read")
            if entry not in coverage:
                coverage.append(entry)
            project = next((row[2] for row in EXAMPLES if quote in row[:2]), None)
            if project:
                candidates.append(dict(**ref, quote=quote, fact=quote, project=project, kind="body",
                                       actor="individual", polarity="positive", checks=[]))
    if not candidates:
        raise PersonalError("No synthetic evidence matched. Use personal --demo --session.")
    return dict(coverage=coverage, candidates=candidates)


class SessionSimulation:
    def analyze(self, data: Request) -> Response:
        if data.live:
            raise PersonalError("Simulation cannot fulfill a live request.")
        if data.stage == "count":
            return Response("30000", "SIMULATION | Example count only: 30000 input tokens.")
        content = json.loads(data.body)["input"][0]["content"]
        if data.stage == "extract":
            output = _extract(content)
        else:
            output = _job(json.loads(content[0]["text"]))
        return Response(json.dumps(output), "SIMULATION | No request or charge.")


def _job(data):
    facts = data["reviewed"]
    edits, assessments, directions = [], [], []
    for line_id, text in data["requirements"].items():
        for old, new, project, keyword in EXAMPLES:
            if keyword not in text:
                continue
            target = next((f for f in facts if f["resume"] and f["quote"] == old), None)
            support = next((f for f in facts if not f["resume"] and f["quote"] == new), None)
            ids = [f["id"] for f in (target, support) if f]
            status = "Supported" if support else "Unknown"
            assessments.append(dict(requirement_id=line_id, status=status,
                                    evidence_ids=ids, eligibility=False))
            if target and support:
                edits.append(dict(target_id=target["id"], original=old, replacement=new,
                                  rationale=f"Shows the requested {keyword} work on the {project} project.",
                                  requirement_id=line_id, evidence_ids=ids, priority="high"))
            else:
                directions.append(f"Check the {project} passage and verify the requested {keyword} work.")
            break
    if not assessments:
        raise PersonalError("No matching synthetic JD. Try a CSV or SQL example.")
    return dict(overview=next(iter(data["requirements"].values())), assessments=assessments,
                recommendations=edits, directions=directions, outcome="edits" if edits else "gap",
                summary="Review the cited project evidence." if edits else "Missing verified evidence.")
