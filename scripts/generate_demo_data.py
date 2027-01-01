"""Generate only the synthetic, supported offline examples in the current workspace."""

from pathlib import Path

from docx import Document
from pydantic import TypeAdapter

from career_assistant.mock_ai_service import DEMO_SECTION, SCENARIOS
from career_assistant.models import CareerFact


def generate() -> None:
    root = Path.cwd().resolve()
    for name, service in SCENARIOS.items():
        folder = root / "input" / "demo" / name
        if folder.resolve() != folder:
            raise ValueError("Refusing a redirected demo directory.")
        # A repeated run must never replace an existing scenario or its files.
        folder.mkdir(parents=True, exist_ok=False)
        data = service.expected_input
        doc = Document()
        doc.add_heading(DEMO_SECTION, level=1)
        for passage in data.resume.passages:
            doc.add_paragraph(passage.text, style="List Bullet")
        with (folder / "resume.docx").open("xb") as stream:
            doc.save(stream)
        with (folder / "job.txt").open("x", encoding="utf-8") as stream:
            stream.write(data.job_description.text + "\n")
        with (folder / "confirmed.json").open("xb") as stream:
            stream.write(TypeAdapter(tuple[CareerFact, ...]).dump_json(data.confirmed_facts, indent=2))
        print(f"Created input/demo/{name}")


if __name__ == "__main__":
    try:
        generate()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Demo generation stopped. Existing files preserved. {exc}") from exc
