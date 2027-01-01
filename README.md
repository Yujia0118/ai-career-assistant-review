# AI Career Assistant

A Windows CLI for reviewing evidence-backed resume replacements. Checkpoint 1
is the accepted offline Mock Demo. Checkpoint 2 Phase A adds local preview,
an offline personal simulation and an opt-in OpenAI adapter. Live verification
and personal acceptance testing are pending.

## Checkpoint 1 — Offline Mock Demo

- Read a simple DOCX resume, a UTF-8 TXT job description and confirmed JSON facts.
- Inspect hard requirements, known gaps, missing evidence and a suggested edit.
- Keep, reject, cancel or accept after explicitly confirming the factual claims.
- Retrieve SQLite history and inspect a separate TXT report for an accepted edit.
- Check source hashes and preserve the original resume and confirmed facts.

Scores, suggested wording and evidence verdicts are predefined for three exact
examples. No model or network call is involved. Use synthetic data only.
Local history includes plaintext input snapshots.

## Quick start

Open **Windows PowerShell** at the repository root, the directory containing
`requirements.txt`. These commands use an existing `.venv` with the pinned
packages. See [environment setup](docs/DEMO.md#environment-setup) for a new
checkout. The verified environment used Windows, Python 3.14.7 and pytest 9.2.0.

Preview the built-in scenarios without creating files or prompting for input.

```powershell
.\.venv\Scripts\python.exe -B -m career_assistant
.\.venv\Scripts\python.exe -B -m career_assistant --scenario mismatch
.\.venv\Scripts\python.exe -B -m career_assistant --scenario adequate
```

Run all offline tests using a private temporary directory and disabled pytest caching.

```powershell
.\.venv\Scripts\python.exe scripts/run_tests.py
```

If the project virtual environment is already active, the equivalent command
is `python scripts/run_tests.py`. The runner uses the interpreter that starts it.

## Interactive demonstration

Follow [the demo guide](docs/DEMO.md) for a repeatable 5–8 minute presentation.
Each rehearsal uses a new workspace. The current working directory determines
where the application reads demo inputs and stores history and reports.

## Checkpoint 2 — Local preview

Use the project environment with the current [pinned dependencies](requirements.txt).
From Windows PowerShell at the repository root, run the following command.

~~~powershell
.\.venv\Scripts\python.exe -B -m career_assistant preview
~~~

Choose R for resume or E for experience. Enter a local path or B to browse.
Compare the text, sequence, page and line or paragraph numbers with the
original. No key, job description or network is required. Nothing is saved.
Use a private terminal. Previewed text may remain in terminal scrollback.

- Use simple single-column text PDFs up to 8 MiB and 30 pages, or simple DOCX
  files up to 5 MiB. The extractor limits each document to 120,000 characters
  and 2,000 passages. Targets refer to extracted text in reading order.
- PDF targets are individual extracted lines. Scans, encryption, form fields,
  images, rotated text and suspected columns may prevent extraction. DOCX
  support excludes tables, external links, mixed formatting and hidden text.
  Check for omissions and incorrect reading order. Stop if the preview is wrong.
  A UTF-8 TXT story can also be previewed. Local preview never sends files.
- Keep personal data out of the Checkpoint 1 run command and its plaintext history.

## Checkpoint 2 — Offline two-job session

Use Windows PowerShell at the repository root. This verified synthetic
rehearsal uses an in-memory PDF and TXT story, no credentials or network.

~~~powershell
.\.venv\Scripts\python.exe -B -m career_assistant personal --demo --session
~~~

1. Check for **OFFLINE SIMULATION**. At COUNT and EXTRACT enter
   `SIMULATE` separately. The count and prices are examples. `SHOW`
   reveals the entire request including encoded file data.
2. Compare both page 1 quotes with the printed synthetic original. Enter
   `Y` separately for each, then `Y` for both ordinary story lines if
   accurate. Review the four facts. At 011-A choose `X` to exit or
   `J` to continue to 011-B.
3. For the inventory job enter `SIMULATE`. Check R1-Q1 against E1-Q3
   and JD line 2. Enter `Y` to verify the claims, then `A` to accept.
   Enter `SAVE` to create a new plaintext `output/approved_*.txt` or
   press Enter to decline. The only replacement should be
   “Built Python scripts for inventory CSV validation.”
4. Choose `N` for the second job without another import. Enter `SIMULATE`.
   The SQL reporting proposal now cites R1-Q2 and E1-Q4. Enter `Y` after
   checking the evidence, then `R` to reject. Expect zero approved
   replacements for this job and no additional file. Choose `X` to exit.

For an alternate exercise use `I` during grouped review. Dispute the first
story with `D`, confirm the second with `Y`, then analyze job 1. Expect
an information gap and Direction Only with no acceptance or export.
Use `E` at the profile or job menu to revisit a fact by ID. Corrections
require separate confirmation and a new analysis. Retry requires fresh
consent. During job review `C` cancels that job. Ctrl+C exits the session.
Only an explicitly saved TXT persists.

Opposite interpretations of the same source passage stay blocked even
after grouped verification. Use `E` to inspect them and reject an incorrect
interpretation with `R` only after checking the original. Skipping or
disputing it leaves the conflict open. With no assessable evidence, review
the profile before requesting analysis. If asked about a possible shortfall,
compare the same scope (for example, total experience versus a minimum).
Choose `N` if uncertain.

Without `--demo`, `personal --session` accepts synthetic manual paths or
the Windows picker. Select one PDF or supported DOCX resume and 0–10
PDF, DOCX or UTF-8 TXT stories (256 KiB each for TXT). Use at most 40 PDF
pages and 20 MiB total. Choose native PDF directly or local text. Layout
failure can offer the native choice after independent safety checks.
The offline simulator recognizes only exact synthetic PDF fixtures and
example passages. It cannot analyze arbitrary resumes or judge meaning.

During profile review, check the extraction warnings against each original.
Page numbers restart at 1 for each native PDF. A warning identifies an
exact synthetic filename alias or a repeated coverage row with the same
status. Only locations marked `read` can supply evidence. An invalid
reference or conflicting status stops extraction. The reported row number
starts at 1 within coverage or candidates and does not identify a PDF page.

Enter an English JD before or after review, paste with a period on a line
by itself or use a UTF-8 TXT file. Follow fresh confirmation prompts.
After profile review, cancel a JD path with `C`. For an empty paste,
type the fresh `RETURN` code to discard it safely. Choose `N` for a new
job without another extraction. A wrong code, EOF or Ctrl+C exits.
Optional job-only context clarifies requirements and cannot establish
experience. Job data, decisions and approvals do not transfer. A new job
uses the same reviewed profile. During an outage start the labeled offline
demo manually with synthetic inputs only.

### Session transmission boundary

No live step is approved. Native counting and extraction each transmit the
complete PDF including metadata and hidden content. Both exclude the JD.
Job generation sends the current JD, optional context and reviewed evidence
without the original PDF. Check actual files, hashes, quote accuracy, pages,
coverage and consent at every stage. Structural checks cannot guarantee file
safety or completeness. Native quote verification requires the owner.

The adapter uses separate COUNT and SEND challenges. Generation disables
storage and cache writes. Monitoring, file screening and retention exceptions
still apply. Count-specific retention is uncertain. See [CP2 §§6–7](docs/DESIGN_CP2.md#6-openai-integration-and-cost).
Native estimation uses counted inputs. Text-only requests use a conservative
byte estimate. EXTRACT allows 25,000 output tokens and JOB allows 6,000.
COUNT sends no output limit. At the recorded rates, 4,336 counted input
tokens give a USD 0.129336 extraction estimate and 30,000 give USD 0.155.
`--budget` and `--session-budget` default to USD 0.50 each as estimate
limits only. A budget below USD 0.125001 blocks even the initial PDF count.
An unaffordable counted estimate blocks SEND.

The preview shows the network read inactivity timeout before authorization.
EXTRACT allows 300 seconds between reads. COUNT, JOB and all connect, write
and pool timeouts use 90 seconds. Total elapsed time can be longer.
A timeout leaves the server outcome unknown. A received incomplete response
can identify a cause such as `max_output_tokens`. Neither produces a profile.
Reported reasoning tokens are already included in output. Failed attempts
may incur charges and retain their reservation. No automatic retry or fallback.

## Checkpoint 2 — Offline review

The following commands describe the retained Task 009 single-job path.

~~~powershell
.\.venv\Scripts\python.exe -B -m career_assistant personal --demo
~~~

This example uses a synthetic resume, two experience documents and a job
description (JD). Read the example payload. Enter SIMULATE, then Y and A
for the first edit, Y and R for the second. Only the CSV edit should remain.
Press Enter to finish without saving. SAVE explicitly exports the displayed
list as a new plaintext file under output/ in the working directory.

To exercise file input, omit `--demo`. Provide a resume and 1–10 supporting
PDF or DOCX files. Paste an English JD with a single period on its own line
to finish, or select a UTF-8 TXT file up to 256 KiB. The offline simulator
only recognizes the example passages. It cannot evaluate arbitrary inputs.

## Checkpoint 2 — Live verification pending

The following historical single-text-request instructions do not authorize
or validate PDF processing. See [CP2 §10](docs/DESIGN_CP2.md#10-verification-and-acceptance)
for the separate session verification plan. No live budget is approved.

Only proceed with separate approval for live use, charges and any personal
data involved. Configure `OPENAI_API_KEY` locally through the environment.
Keep it out of command arguments, source control, transcripts and reports.
No availability probe is performed. Account access and quality remain unverified.

~~~powershell
# Stage 2 only after approval. Stage 3 requires separate approval.
.\.venv\Scripts\python.exe -B -m career_assistant personal --demo --live
~~~

For Stage 3, use the same synthetic command in three new processes, with
the same model, materials and prompt. Authorize each attempt separately.
Exclude Stage 2. Compare targets, evidence, attribution, priority and usage.

~~~powershell
# Personal UAT only with separately authorized materials and transmission.
.\.venv\Scripts\python.exe -B -m career_assistant personal --live
~~~

Inspect all extracted material and the full outgoing JSON. Only the exact
displayed SEND code authorizes one attempt. Anything else cancels. Each
retry requires a fresh preview and approval. A timeout may still incur charges.
The foreground request sends text and opaque IDs, disables response storage
and requests no prompt cache writes. [Provider retention](https://developers.openai.com/api/docs/guides/your-data)
may still apply. Personal mode keeps no application history. The OS and
terminal can retain information outside the application's control.

The only priced candidate is `gpt-6.1-terra`, Standard short text tier.
The [published rates](https://developers.openai.com/api/docs/pricing) checked
on 2026-12-31 are USD 1 input and USD 5 output per million uncached tokens.
The local estimate uses UTF-8 request bytes plus 1,024 for framing and 6,000
maximum output tokens. Estimates may differ from billing and cannot cap charges.
The default estimated budget is USD 0.50 per attempt (`--budget`). Unpriced
models (`--model`), rates older than 30 days, oversized or over-budget requests
stop before transmission. A developer must recheck rates before refreshing
`pricing.py`. Offline examples use the recorded rates. The single-job path
uses 90-second SDK timeouts, one request at a time per process, no retries
and no automatic fallback.

Verify each proposed change against the cited source and job requirement.
Only Y enables a separate Accept decision. N and U block the item. Skip or
cancel when needed. Automated checks are conservative and cannot prove truth.
Only explicitly approved items can be exported. Follow the displayed SAVE
prompt, which includes a code for pasted jobs. Errors can leave a partial
authorized export. No original document or confirmed fact is updated.
Saved material reuse after restart belongs to Phase B.

## Project documents

- [Design and Checkpoint 1 criteria](docs/DESIGN.md)
- [Checkpoint 2 technical design and acceptance criteria](docs/DESIGN_CP2.md)
- [Technical verification and acceptance matrix](docs/ACCEPTANCE.md)
- [Progress and handoff](docs/PROGRESS.md)
- [Product roadmap and Checkpoint 2 priorities](docs/ROADMAP.md)
