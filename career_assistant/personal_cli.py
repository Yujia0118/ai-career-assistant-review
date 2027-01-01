"""Interactive personal commands. Keep document contents out of argv and logs."""

import logging
import secrets
import sys
from argparse import Namespace
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import documents, personal_workflow as workflow, pricing, reports
from .personal_documents import PersonalError, Source, extract, job_description
from .personal_models import Materials, Recommendation, Review
from .personal_validation import blocks, ranked


class MenuCancelled(KeyboardInterrupt):
    """A menu cancellation can leave an active session open."""


def choose(prompt: str, options: set[str]) -> str:
    while True:
        answer = input(prompt + "\n> ").strip().upper()
        if answer == "C":
            raise MenuCancelled
        if answer in options:
            return answer
        print("Choose a displayed option or C to cancel.")


def _browse(pattern: str) -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return ""
    try:
        root = tk.Tk()
        try:
            root.withdraw()
            return filedialog.askopenfilename(parent=root, filetypes=[("Supported files", pattern)])
        finally:
            root.destroy()
    except tk.TclError:
        return ""


def select(label: str, pattern: str = "*.pdf *.docx") -> Path:
    while True:
        name = input(f"{label} ({pattern}) | Enter local path, B to browse or C to cancel\n> ").strip()
        if name.upper() == "C":
            raise MenuCancelled
        if name.upper() == "B":
            name = _browse(pattern)
            if not name:
                print("No selection or dialog unavailable. Enter a path or cancel.")
        if name:
            return Path(name.strip('"'))


def preview(source: Source) -> None:
    print(f"\n{source.id} | {len(source.passages)} passages | SHA-256 {source.digest or 'built-in sample'}")
    for part in source.passages:
        print(f"[{part.id}] {part.location} | {part.text}")
    print("Check reading order, visibility and completeness against the original.")


def collect() -> Materials:
    resume = extract(select("R1 resume"), "R1")
    preview(resume)
    experience = []
    while True:
        key = f"E{len(experience) + 1}"
        experience.append(extract(select(f"{key} experience"), key))
        preview(experience[-1])
        if len(experience) == 10 or choose("Add another document? [Y/N]", {"Y", "N"}) == "N":
            break
    if choose("Job description: [P] Paste  [F] TXT file", {"P", "F"}) == "F":
        job = job_description(select("Job description", "*.txt"))
    else:
        print("Paste JD. End with a line containing only . or cancel with Ctrl+C.")
        lines = []
        size = 0
        while (line := input()) != ".":
            size += len(line) + 1
            if size > documents.JD_LIMIT:
                raise PersonalError("Job description too long.")
            lines.append(line)
        job = job_description("\n".join(lines))
    preview(job)
    if choose("Is the extraction complete, visible and in order? [Y/N]", {"Y", "N"}) != "Y":
        raise PersonalError("Check the layout or choose another document. Nothing sent.")
    return Materials(resume, tuple(experience), job)


def show_read_timeout(request: workflow.Request) -> None:
    print(f"Read timeout: {request.read_timeout:g} seconds of network read inactivity. "
          "No total request deadline.")


def authorize(request: workflow.Request) -> bool:
    # Pasted JD lines must not be able to pre-answer a live consent prompt.
    action = f"SEND {secrets.token_hex(3)}" if request.live else "SIMULATE"
    print("\nOPENAI REQUEST PREVIEW" if request.live else "\nOFFLINE SIMULATION | Example payload only")
    print(request.body)
    print(f"Standard text pricing checked {pricing.VERIFIED}. No tools or cache writes requested.")
    print(f"Estimated input tokens (byte estimate): {request.quote.input_tokens}")
    print(f"Estimated USD {request.quote.estimated:.6f} | Budget USD {request.quote.budget}")
    show_read_timeout(request)
    print("Estimate only. No billing guarantee. One attempt, no automatic retries or fallback.")
    if request.live:
        print("Send the above text to OpenAI for one paid analysis. No file upload or local history.")
        print("Provider monitoring and retention may apply even with response storage disabled.")
    return input(f"Type {action} to proceed. Anything else cancels.\n> ").strip() == action


def review(materials: Materials, edits: list[Recommendation],
           problems: list[str | None] | None = None,
           corrections: dict[str, str] | None = None) -> list[Review]:
    sources = {p.id: p for doc in materials.sources for p in doc.passages}
    decisions = []
    reasons = blocks(materials, edits)
    if problems is not None:
        reasons = [a or b for a, b in zip(reasons, problems, strict=True)]
    for i, (edit, reason) in enumerate(zip(edits, reasons, strict=True), 1):
        if materials.session:
            materials.verify()
        print(f"\nRecommendation {i}/{len(edits)} | {edit.priority.upper()}")
        if reason:
            print(f"Blocked: {reason}")
            decisions.append(Review(edit, "blocked"))
            continue
        print(f"Job requirement [{edit.requirement_id}]: {sources[edit.requirement_id].text}")
        print(f"Original [{edit.target_id}]: {edit.original}\nProposed: {edit.replacement}")
        print(f"Rationale: {edit.rationale}\nSupporting evidence (raw documents):")
        for key in edit.evidence_ids:
            part = sources[key]
            print(f"[{key}] {part.location} | {part.text}")
            if corrections and key in corrections:
                print("Reviewed correction: " + corrections[key])
        fact = choose("Does the evidence support every claim and attribution? "
                      "[Y] Verified  [N] No  [U] Uncertain  [S] Skip  [C] Cancel", {"Y", "N", "U", "S"})
        if fact == "Y":
            decision = choose("[A] Accept  [R] Reject  [S] Skip  [C] Cancel", {"A", "R", "S"})
            decisions.append(Review(edit, {"A": "accept", "R": "reject", "S": "skip"}[decision], True))
        else:
            decisions.append(Review(edit, "skip" if fact == "S" else "blocked"))
        print(f"Decision: {decisions[-1].decision}")
        if materials.session:
            materials.verify()
    if all(reasons):
        raise PersonalError("All proposals failed validation. No edits released.")
    return decisions


def show_approved(materials: Materials, decisions: list[Review]) -> int:
    materials.verify()
    approved = [d.item for d in decisions if d.decision == "accept" and d.verified]
    print(f"\nAPPROVED REPLACEMENTS ({len(approved)})")
    if not approved:
        return 0
    locations = {p.id: p.location for p in materials.resume.passages}
    text = "\n\n".join(
        f"[{item.target_id}] {locations[item.target_id]}\nOriginal: {item.original}\n"
        f"Replacement: {item.replacement}" for item in approved
    )
    print(text)
    action = "SAVE"
    if materials.job.path is None and materials.resume.path is not None:
        # Do not let the tail of a pasted job description authorize a file write.
        action += " " + secrets.token_hex(3)
    if input(f"Type {action} to store this list in a new plaintext TXT under output/. "
             "Anything else finishes without saving.\n> ").strip() != action:
        print("No export saved.")
        return 0
    materials.verify()
    try:
        name = reports.write_approved_text(text)
    except (OSError, ValueError):
        raise PersonalError("Edits accepted, export failed. A partial file may remain in output/.") from None
    try:
        materials.verify()
    except PersonalError:
        raise PersonalError("Source changed or unavailable during export. Output may be stale. "
                            "Run a fresh analysis.") from None
    print(f"Saved output/{name}")
    return 0


def personal(args: Namespace) -> int:
    try:
        budget = Decimal(args.budget)
    except InvalidOperation:
        raise PersonalError("Invalid USD budget.") from None
    print("PERSONAL ANALYSIS | In memory only. No career facts will be updated.")
    if args.live:
        print("LIVE MODE | A paid OpenAI request requires your explicit approval after preview.")
    else:
        print("OFFLINE SIMULATION | Only the synthetic examples produce edits.")
    if args.demo:
        materials = workflow.sample_materials()
        for doc in materials.sources:
            preview(doc)
    else:
        materials = collect()
    if args.live:
        from .openai_service import OpenAIService
        service = OpenAIService()
    else:
        service = workflow.SimulatedService()
    result = workflow.analyze(materials, service, authorize, print, live=args.live,
                              model=args.model, budget=budget)
    if result is None:
        print("Cancelled. Nothing sent.")
        return 130
    edits = ranked(result)
    if not edits:
        print(f"NO SUGGESTION | {result.no_change_reason}")
        return 0
    return show_approved(materials, review(materials, edits))


def run_personal(args: Namespace) -> int:
    previous = logging.root.manager.disable
    try:
        # Third-party debug and parser messages may include personal data.
        logging.disable(logging.CRITICAL)
        if args.command == "personal":
            if args.session:
                from .personal_session import run_session
                return run_session(args)
            return personal(args)
        print("LOCAL PREVIEW | No uploads, history or saved copies.")
        role = choose("[R] Resume  [E] Experience document  [C] Cancel", {"R", "E"})
        pattern = "*.pdf *.docx *.txt" if role == "E" else "*.pdf *.docx"
        preview(extract(select("Document", pattern), role + "1"))
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 130
    except PersonalError as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    except Exception:
        print("Operation failed. Check your inputs and installation.", file=sys.stderr)
        return 1
    finally:
        logging.disable(previous)
