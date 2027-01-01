"""Interactive Phase A sessions. No persistent history or implicit requests."""

import json
import secrets
from decimal import Decimal, InvalidOperation
from hashlib import sha256

from . import personal_cli as cli, pricing, reports
from .personal_documents import LayoutError, PersonalError, Source, extract, job_description
from .personal_jobs import approved_text, job_request, material_view, reasons, validate_result
from .personal_models import Decisions, Extraction, Job, JobResult
from .personal_profile import build_profile, describe, readable, review_profile, revise
from .personal_requests import Attempts, Cancelled, extraction
from .session_demo import EXAMPLES, JOBS, SessionSimulation, demo_sources


def confirm_text(label: str) -> None:
    # Generate the challenge after reading data. A pasted tail cannot answer it.
    challenge = f"CONFIRM {secrets.token_hex(3)}"
    if input(f"Type {challenge} to use this {label}. Anything else exits.\n> ").strip() != challenge:
        raise KeyboardInterrupt


def read_job(*, recover: bool = False) -> Source:
    if cli.choose("[P] Paste English JD  [F] UTF-8 TXT", {"P", "F"}) == "F":
        job = job_description(cli.select("JD", "*.txt"), session=True)
    else:
        print("Paste JD. Finish with a line containing only a period.")
        lines = []
        size = 0
        while (line := input()) != ".":
            size += len(line.encode("utf-8")) + 1
            if size > 256 * 1024:
                raise KeyboardInterrupt
            lines.append(line)
        try:
            job = job_description("\n".join(lines), session=True)
        except PersonalError as error:
            print(error)
            if not recover:
                raise KeyboardInterrupt from None
            # Even a lone terminator can be followed by pasted menu commands.
            challenge = f"RETURN {secrets.token_hex(3)}"
            prompt = f"Type {challenge} to discard the paste and return. Anything else exits.\n> "
            if input(prompt).strip() != challenge:
                raise KeyboardInterrupt from None
            raise cli.MenuCancelled from None
        cli.preview(job)
        confirm_text("JD")
    return job


def identity(s: Source) -> None:
    label = str(s.path) if s.path else "in-memory"
    mode = "FULL PDF including metadata, hidden text and images" if s.native else "selected text only"
    print(f"{s.id} | {label!r} | {len(s.raw)} bytes | {s.pages} PDF pages | SHA-256 {s.digest} | {mode}")


def collect_source(key: str) -> Source:
    pattern = "*.pdf *.docx" if key == "R1" else "*.pdf *.docx *.txt"
    path = cli.select(key, pattern)
    native = False
    if path.suffix.lower() == ".pdf":
        native = cli.choose("[N] Native PDF  [L] Local text only", {"N", "L"}) == "N"
    try:
        source = extract(path, key, native=native)
    except LayoutError as error:
        print(error)
        source = extract(path, key, native=True)
        if cli.choose("Native safety checks passed. Select full PDF instead? [Y/N]", {"Y", "N"}) != "Y":
            raise Cancelled("Native route declined. Nothing sent.")
    identity(source)
    if not source.native:
        cli.preview(source)
        if cli.choose("Complete and correct? [Y/N]", {"Y", "N"}) != "Y":
            raise Cancelled("Check the original. Native PDF is available on selection.")
    return source


def intake():
    sources = [collect_source("R1")]
    while len(sources) <= 10 and cli.choose("Add a story? [Y/N]", {"Y", "N"}) == "Y":
        sources.append(collect_source(f"E{len(sources)}"))
    return tuple(sources)


def authorize(request, current, remaining):
    stage = request.stage
    print(f"\n{'LIVE' if request.live else 'OFFLINE SIMULATION'} | {stage.upper()} | "
          f"POST https://api.openai.com/v1{request.endpoint} | revision {current.revision}")
    for s in current.sources:
        if stage == "job" and s.id != "J":
            print(f"{s.id} | SHA-256 {s.digest} | reviewed text only, no file")
        else:
            identity(s)
    body = json.loads(request.body)
    binary = False
    for part in body["input"][0]["content"]:
        if "file_data" in part:
            binary = True
            part["file_data"] = "[entire PDF identified above, Base64]"
    print(json.dumps(body, indent=2 if request.live else None, ensure_ascii=True))
    print("Request SHA-256:", sha256(request.body.encode()).hexdigest())
    if binary:
        print("Counting and generation each transmit the complete listed PDFs.")
    print(f"Standard short rates checked {pricing.VERIFIED} | max input 272000 | "
          f"attempt budget USD {request.quote.budget} | session remaining USD {remaining}")
    if stage == "count":
        print(f"Free count only. Planned extraction output cap: {pricing.EXTRACTION_OUTPUT_LIMIT}. "
              "Generation price unknown until count succeeds.")
    else:
        print(f"Input tokens (count or local text estimate): {request.quote.input_tokens}. "
              f"Output cap {body['max_output_tokens']}. Estimate USD {request.quote.estimated:.6f}.")
        if request.live:
            print("SEND authorizes one paid generation with the displayed input.")
    cli.show_read_timeout(request)
    print("One attempt. No retries or fallback. Timeout may be billed. Estimates cannot cap billing.")
    print("No app history. Provider monitoring up to 30 days with legal and safety exceptions. "
          "Files are screened. Count-specific retention uncertain. No zero-retention guarantee.")
    action = "COUNT" if stage == "count" else "SEND"
    action = f"{action} {secrets.token_hex(3)}" if request.live else "SIMULATE"
    answer = input(f"Type {action} for this step only or SHOW for the full request. "
                   "Anything else cancels.\n> ").strip()
    if answer == "SHOW":
        print(request.body)
        answer = input(f"Type {action} for this step only. Anything else cancels.\n> ").strip()
    return answer == action


def run_session(args):
    try:
        limit, total = Decimal(args.budget), Decimal(args.session_budget)
    except InvalidOperation:
        raise PersonalError("Invalid USD budget.") from None
    if args.live:
        from .openai_service import OpenAIService
        service = OpenAIService()
        print("LIVE | Separate authorization required for every transmission.")
    else:
        service = SessionSimulation()
        print("OFFLINE SIMULATION | Synthetic examples only. No network, billing or history.")
    attempts = Attempts(service, authorize, args.live, limit, total)
    first = None
    if args.demo:
        sources = demo_sources()
        print("Synthetic PDF original | page 1")
        for row in EXAMPLES:
            print(row[0])
    else:
        if cli.choose("Enter a JD now? [Y/N]", {"Y", "N"}) == "Y":
            first = read_job()
        sources = intake()
    try:
        result = attempts.run(lambda: extraction(sources, args.model), Extraction)
    except Cancelled as error:
        print(error)
        return 130
    profile = review_profile(build_profile(sources, result))
    print("011-A | Session profile reviewed. Check for missing or inaccurate information.")
    for item in profile.evidence:
        fact = item.correction or item.candidate.fact
        print(f"[{item.id}] {item.state} | {item.candidate.project} | {fact}")
    show_conflicts(profile)
    while True:
        action = cli.choose("[J] Analyze job  [E] Revise profile  [X] Exit", {"J", "E", "X"})
        if action == "X":
            return 0
        if action == "J":
            break
        profile = change_profile(profile)
    return jobs(profile, first, attempts, args)


def show_conflicts(profile):
    conflicts = profile.conflicting_ids()
    if conflicts:
        print("Unresolved evidence conflict:", ", ".join(sorted(conflicts)))
        print("Both interpretations are excluded. Use [E] to review the original and [R] to reject "
              "an incorrect interpretation. Leave unresolved if unsure.")


def change_profile(profile):
    for item in profile.evidence:
        describe(item)
        print("Status:", item.state)
    try:
        updated = revise(profile, input("Evidence ID to review:\n> ").strip())
    except PersonalError as error:
        print(error)
        return profile
    print("Profile revision", updated.revision, "| Analyze again for fresh decisions.")
    show_conflicts(updated)
    return updated


def get_job(number, first, demo):
    if first:
        source = first
    elif demo and number <= len(JOBS):
        source = job_description(JOBS[number - 1], session=True)
    else:
        source = read_job(recover=True)
    print(f"\nJOB {number}")
    cli.preview(source)
    context = ""
    if not demo or number > len(JOBS):
        print("Short or incomplete JD? Clarify missing requirements if needed.")
        context = input("Optional job-only context (never applicant evidence). Enter to skip:\n> ")
        if context:
            if not readable(context):
                raise KeyboardInterrupt
            confirm_text("job-only context")
    return Job(number, source, context)


def confirm_shortfall(requirement, cited):
    print(f"Check possible shortfall against this requirement: {requirement}")
    for item in cited:
        describe(item)
    return cli.choose("Does this evidence establish a shortfall for the same scope "
                      "(e.g. total experience, not one project)? [Y] Yes  [N] No or uncertain",
                      {"Y", "N"}) == "Y"


def display_result(profile, job, result):
    edits = validate_result(profile, job, result, confirm_shortfall=confirm_shortfall)
    lines = {p.id: p.text for p in job.description.passages}
    refs = {e.id: e for e in profile.evidence}
    print(f"\nJOB OVERVIEW\n{result.overview}\n\nCANDIDATE ANALYSIS")
    for check in result.assessments:
        flag = " | ELIGIBILITY: verify separately" if check.eligibility else ""
        print(f"[{check.requirement_id}] {lines[check.requirement_id]} | {check.status}{flag}")
        for key in check.evidence_ids:
            evidence = refs[key]
            label = "Resume shows" if evidence.candidate.source == "R1" else "Supporting evidence"
            if evidence.state == "disputed":
                label = "Disputed, no factual support"
            print(f"{label} [{key}] {evidence.location}: {evidence.candidate.quote}")
            if evidence.correction:
                print("User correction: " + evidence.correction)
    if result.outcome == "mismatch":
        if cli.choose("Severe mismatch. [S] Stop  [V] View remaining analysis", {"S", "V"}) == "S":
            return []
    print("\nDETAILED RECOMMENDATIONS")
    for direction in result.directions:
        print(f"Direction Only (cannot accept or export): {direction}")
    decisions = []
    if not edits:
        print({"gap": "INFORMATION GAP", "adequate": "NO CHANGE JUSTIFIED",
               "mismatch": "SEVERE MISMATCH"}[result.outcome])
    else:
        problems = reasons(profile, job, edits)
        by_line = {a.requirement_id: a for a in result.assessments}
        for i, edit in enumerate(edits):
            requirement = by_line.get(edit.requirement_id)
            if (not requirement or requirement.status not in {"Supported", "Partial"}
                    or not set(requirement.evidence_ids).intersection(edit.evidence_ids)):
                problems[i] = "Missing verified requirement link."
        if any(problems):
            print("Check blocked targets against the exact resume passage and clarify evidence before retrying.")
        materials = material_view(profile, job)
        corrections = {e.id: e.correction for e in profile.evidence if e.correction}
        for start in range(0, len(edits), 5):
            if start and cli.choose("Review more? [Y/N]", {"Y", "N"}) != "Y":
                break
            group = edits[start:start + 5]
            checks = problems[start:start + 5]
            materials.verify()
            if all(checks):
                for reason in checks:
                    print(f"Blocked: {reason}")
            else:
                decisions.extend(cli.review(materials, group, checks, corrections))
    print(f"\nSUMMARY\n{result.summary}")
    return decisions


def export(profile, job, decisions, demo):
    text = approved_text(profile, job, decisions)
    accepted = sum(r.decision == "accept" for r in decisions.reviews)
    print(f"APPROVED REPLACEMENTS ({accepted})")
    if not text:
        return
    print(text)
    action = "SAVE" if demo else "SAVE " + secrets.token_hex(3)
    if input(f"Type {action} to export this list to a new plaintext output/ TXT. "
             "Enter to skip.\n> ").strip() != action:
        print("No export saved.")
        return
    if approved_text(profile, job, decisions) != text:
        raise PersonalError("Stale export blocked.")
    try:
        name = reports.write_approved_text(text)
    except (OSError, ValueError):
        raise PersonalError("Accepted, export failed. A partial file may remain.") from None
    try:
        approved_text(profile, job, decisions)
    except PersonalError:
        raise PersonalError("Source changed during export. Output may be stale.") from None
    print(f"Saved output/{name}")


def analyze_job(profile, job, attempts, model, demo):
    result = attempts.run(lambda: job_request(profile, job, model), JobResult)
    reviews = display_result(profile, job, result)
    export(profile, job, Decisions(job, profile, tuple(reviews)), demo)


def jobs(profile, first, attempts, args):
    number = 1
    job = None
    while True:
        try:
            if job is None:
                job = get_job(number, first, args.demo)
            analyze_job(profile, job, attempts, args.model, args.demo and number <= len(JOBS))
        except cli.MenuCancelled:
            print("Job cancelled. No decisions carried forward.")
        except Cancelled as error:
            print(error)
        except PersonalError as error:
            print(f"Job stopped: {error}")
        first = None
        action = cli.choose("[N] New job  [R] Retry current job  [E] Review profile  [X] Exit",
                            {"N", "R", "E", "X"})
        if action == "X":
            return 0
        if action == "E":
            profile = change_profile(profile)
        if action == "N":
            job = None
            number += 1
