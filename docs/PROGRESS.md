# AI Career Assistant — Project Progress

## Current Milestone

**Checkpoint 2 — Personal Career Assistant** is in Phase A, Task 013 offline.
[DESIGN_CP2.md](DESIGN_CP2.md) records the design and its amendments.
The owner approved this separate design location.
[DESIGN.md](DESIGN.md) preserves Checkpoint 1 and inherited decisions.
[ROADMAP.md](ROADMAP.md) sets product priorities. This file tracks delivery,
verification and approvals. See the [CLI instructions](../README.md#checkpoint-2--local-preview).

## Current Status

- **Checkpoint 1 closed** — The owner formally accepted Task 006 and the
  Offline Mock Demo. See the [decision record](ACCEPTANCE.md#decision-record)
  and [approved design](DESIGN.md). Fresh installation remains deferred.
- **Task 009** — Owner reported independent review and acceptance of the
  offline scope. 18/21 independent cases matched. Heading targets, implicit
  project attribution and negation remain risks. Both real PDFs failed local
  preview. Retain the [validation freeze](#validation-feature-freeze).
- **Task 010** — Owner approved the revised [CP2 contract](DESIGN_CP2.md).
  Native PDF addresses preview failures. JD-independent review supports
  two jobs without repeated imports. Phase B persistence remains deferred.
- **Task 011** — 011-A and 011-B authorized as one offline Phase A batch.
  The owner reported 25 independent V2 checks and 612 offline tests passing.
  The Task 012 baseline is `f0d2a1a`, including the Unmet confirmation fix.
- **Tasks 012–013** — Offline changes verified. Independent review is next.
  Live retesting needs separate authorization. Native quality, consistency,
  blind JD evaluation, private owner UAT and Phase A acceptance remain pending.

## Task 013 — Extraction location references

- **Owner observation** — Four native PDFs (1+3+3+3 pages) returned 4,336
  input and 8,339 output tokens (including 100 reasoning), 12,675 total.
  Parsing succeeded. Profile construction stopped at coverage validation
  with exit 1. No raw response is available. The failed key and cause remain
  unknown.
- **Change** — Added the shared source map and strict location rules in
  [D06](DESIGN_CP2.md#5-local-extraction-and-evidence). Diagnostics identify
  the collection, one-based row and cause without echoing untrusted values.
  New instructions can change request hashes and counts.
- **Offline verification** — Four distinct synthetic cases produced the
  former generic error. All five initial checks including valid reversed
  coverage now pass. Windows verification passed 413 focused tests in
  7.53 s and 687 full tests in 18.93 s (641 retained, 46 new). The SDK used
  fake transport. The two-job simulation exited 0 with one extraction, one
  acceptance and one rejection. The reported live case remains unverified.

## Task 012 — Extraction timeout and output budget

- **Owner observation** — COUNT returned 4,336 tokens for four PDFs (ten
  pages). After SEND the CLI reported Timeout, unknown usage and no profile.
  The dashboard displayed one request, 12,336 total tokens and USD 0.04.
  The 8,000 difference matches the old output cap. A read timeout and cap
  exhaustion are hypotheses. The subtype, final server status, completeness
  and exact charge are unknown.
- **Change** — Session EXTRACT uses a 300-second read inactivity timeout
  and a 25,000-token output cap. Other timeouts remain 90 seconds. JOB
  retains 6,000 output tokens. COUNT omits the cap. Preview, budget checks
  and reservation use the same generation limit. Diagnostics distinguish
  typed timeouts from incomplete responses and report available usage.
- **Offline verification** — Windows, project environment. 367 focused
  tests passed in 7.48 s and 641 full tests in 19.22 s (618 retained, 23 new).
  Mock transport verified SDK requests, estimates, failure isolation and
  zero retries. The synthetic session exited 0 with one extraction, one CSV
  acceptance and one SQL rejection. No live retest or billing verification.

## Task 011 offline checkpoints

- **011-A** — Initial synthetic two-job scaffold exercised two distinct
  targets. In the integrated intake rehearsal, simulated PDF counting and
  extraction led to two reviewed resume quotes, grouped story review and
  exit before any JD. Fake SDK tests exercised readable and layout-problem
  PDFs and blocked changed requests. No live verification.
- **011-B** — Synthetic inventory CSV and SQL reporting jobs used the
  same resume and selected different passages. A verified, accepted CSV
  change alone reached TXT. Rejection produced no second change. Short
  paste, job-only context, stale approvals, correction and retry exercised
  offline. Independent review and owner acceptance pending.
- **Verification** — Windows PowerShell, project environment. 307 focused
  tests passed in 5.94 s across the seven personal, pricing and SDK test
  files. The offline runner passed **581 tests in 17.96 s** (505 retained
  plus 76 new, no prior assertions changed). The three original Mock
  commands produced 75, 10 and 100 with the expected outcomes. A scripted
  [Windows rehearsal](../README.md#checkpoint-2--offline-two-job-session)
  in a fresh temporary directory exited 0 with exactly one 125-byte TXT
  matching the accepted content. No real API traffic, personal materials or charges.
- **Limits** — Simulation recognizes only fixtures. A source-supported
  reordering passed. Changing “Built” to “Developed” still triggers the
  vocabulary gate. This is an unresolved false block. Native completeness,
  uniqueness, polarity and attribution require original-document review.
  Corrections clarify interpretations. They cannot replace source text.
  Optional job context does not establish applicant experience.
- **Task 011 review plan** — Independent re-review of the integrated offline changes,
  especially native safety, consent boundaries, job isolation and evidence.
  After review only, seek separate approval for synthetic live feasibility,
  then consistency, private owner UAT and final acceptance per CP2 §10.
  No Phase B implementation or implicit budget.

### Task 011 independent review remediation

- Opposite polarities for the same source version, location, exact quote,
  project and actor are excluded from support through export until explicit
  rejection resolves the conflict. Revisions invalidate approvals. This
  does not detect general semantic contradictions.
- Empty reviewed evidence stops before job authorization or budget use.
  Unknown-only results cannot justify adequate coverage. A matching positive
  quote cannot establish a deficit.
- After review, a fresh return code protects recovery from an empty paste.
  Cancelling a JD path preserves the profile. Same-path synthetic
  `Live-JD.txt` replacement reused one extraction and blocked stale exports.
- Before fixes, seven of eight targeted cases failed (empty TXT passed).
  After fixes all eight passed. Windows verification passed 338 focused
  tests in 6.62 s and 612 full tests in 18.24 s (581 retained, 31 new).
  The two-job simulation exited 0. Isolated SAVE verified approved-only
  output. No live or personal verification. Owner acceptance pending.

### Task 011 final Unmet confirmation fix

- Negative and mixed citations bypassed human confirmation, allowing an
  unrelated SQL statement to establish a Python CSV shortfall. Every Unmet
  assessment that passes the existing evidence checks now requires separate
  confirmation against the exact requirement and all citations. Missing or
  declined confirmation stops the result as Unknown before mismatch display.
- Targeted checks improved from 5 failures and 11 passes to 16 passes.
  Windows verification passed 344 focused tests in 6.78 s and 618 full
  offline tests in 18.36 s (612 retained, 6 new). The two-job simulation
  exited 0 with one CSV acceptance and one SQL rejection. Relevance still
  requires human judgment. No semantic heuristics were added.

## Completed Tasks

- `963f732` — Recorded Python dependencies and Git ignore rules.
- `d22f1a2` — Established project instructions in [AGENTS.md](../AGENTS.md).
- `051fffc` — Documented the architecture and Mock Demo acceptance criteria.
- `9c51ea4` — Established project progress tracking and developer handoff.
- `ed16aa9` — Core Mock Workflow implemented, verified and accepted by the project owner.
- `48ce69f` — File Input, User Review and Persistence, including R01–R04,
  reviewed, accepted and committed by the owner. R05 was assigned to Task 006.
- `43caf1a` — Task 006 completed offline verification and demo preparation.
- `fded3a5` — Task 007 closed Checkpoint 1 and established the product
  roadmap. The owner accepted the documentation. Document checks passed,
  including preservation of the acceptance matrix and six-run record.
- `400b963` — Task 008 established the owner-accepted Checkpoint 2 technical
  design and criteria. The separate design document is an approved exception.
- `b522ada` — Task 009 accepted offline, 505 historical passes including
  191 focused. Live and Phase A acceptance were outside this decision.

## Task 009 — Phase A offline evidence

2026-12-31, Windows x64, project Python 3.14.7. The existing offline runner
passed 274 tests before and after dependency installation. Reviewed pip's
dry run first. Added pypdf 7.4.2, openai 3.77.0 and eight required packages.
All 13 prior pins were retained. All 23 match the environment. pip check
found no broken requirements. The pre-review offline run passed **391 tests**
in 16.07 seconds. No live calls or personal materials were used.

| Criteria | Evidence and boundary |
| --- | --- |
| CPA-01–04 | Existing Mock regression and synthetic PDF, DOCX, multiple sources, pasted and file JD tests. Separate processes exercised manual paths and a mixed PDF/DOCX session. File picker simulated. |
| CPA-05–07 | Preview and SDK payload matched in mock transport. Denials, changed inputs, budget and retry checks, zero unauthorized requests, no SQLite and synthetic marker checks on success, failure and cancellation. |
| CPA-08 | Pending. No live Responses API verification. |
| CPA-09–12 | Offline ranking, targeting, citation checks, unsupported attribution, factual review, individual decisions and justified no-change. Real recommendation quality is unknown. |
| CPA-13–14 | Separate consent for accepted-only TXT, collision and failure tests, source changes before and during review or export. A synthetic rehearsal verified unchanged inputs and no application history. |
| CPA-15 | Installed SDK with fake transport verified usage reporting, refusals, malformed responses, timeouts, connection and HTTP failures. Real usage and charges remain unverified. |

The personal workflow keeps sessions in memory and bypasses Mock persistence.
The offline simulator recognizes only fixture text. Extraction is conservative,
especially for PDF columns, images and wrapped lines. Check each preview.
Vocabulary checks may reject valid paraphrases and cannot establish meaning.
Use independent factual review. See [pricing and live instructions](../README.md#checkpoint-2--live-verification-pending).
The estimate expires after 30 days. Phase B storage has not been implemented.

### Task 009 independent review revisions

- **Owner report before revisions** — 391 tests passed in 15.83 seconds.
  pip check found no broken requirements. The Windows picker worked.
  The owner's real resume stopped at PDF page 1 with an unreliable layout
  error. The exact cause in the owner's file remains unknown.
- **R01** — Independent review identified false layout rejections. Synthetic
  tests reproduced wide same-row gaps and a footer drawn before the body.
  Recognize narrow date, location and pagination formats, check decoded text
  and preserve page numbers in reading order. Ambiguous columns, split labels
  and unusual encodings can still stop preview. Compare with the original.
- **R02** — The validator pooled numbers across citations, allowing a 5%
  cancellation increase to replace a 2% profit increase. Reproduced and blocked
  before review. Require one intact quantified statement aligned with the
  target and reject conflicting figures in matching contexts. This can reject
  valid rewrites and cannot resolve paraphrases, implicit project boundaries
  or general semantic conflicts. Human verification remains mandatory.
- **R03** — The project runner passed **422 tests in 16.17 seconds** including
  31 new cases. pip check found no broken requirements. The default, mismatch
  and adequate Mock commands returned the expected suggestion or explained
  no-change result. Revision verification used synthetic inputs only.

### Task 009 final targeted revisions

- **R04** — A cited 25% latency reduction passed despite an uncited 20%
  reduction in the supplied experience. Check matching numeric statements
  across all resume and experience passages, excluding the JD. Only cited
  passages can support a proposal. Implicit project boundaries and reworded
  conflicts still require structured evidence and user resolution.
- **R05** — Removing a percentage bypassed attribution checks. Block explicit
  increase/decrease and rise/fall reversals before review. Mixed directions
  may be rejected and other phrasing can escape detection.
- **R06** — Digits in S3, EC2, IPv4 and HTML5 triggered quantity checks.
  Preserve those identifiers while checking other digits, including versions,
  dates and amounts. Changes to these identifiers and unfamiliar names with
  digits may still block valid rewrites. Human verification remains essential.
- **R07** — The owner accepts limited auxiliary preview compatibility only.
  Independent review and synthetic reproductions showed layout rejection
  with font-specific encoding, whitespace-only drawing operations and split
  footer pagination. Neither real file was inspected by Codex. Parser and
  safety checks are unchanged. The current text workflow still stops on
  extraction failure. Future native PDF processing needs separate file safety,
  integrity, privacy, cost and transmission checks independent of preview.
- **Offline verification** — 113 focused tests passed. The project runner
  passed **455 tests in 15.68 seconds** including 33 additional cases.
  pip check found no broken requirements. All three built-in Mock scenarios
  retained their expected results. No live or personal analysis was run.

### R08–R10 bounded revisions

The third independent review reported 455 full and 113 focused tests passing
on Linux with Python 3.13.5. Additional synthetic scenarios exposed gaps in
the approval path. Before the fixes, all four mixed proposals reached factual
review. Only one was supported.

- **R08** — Compare numeric conflicts using temporary text with separated
  leading bullets removed, percentage spacing joined and unambiguous decimal
  percentage zeros trimmed. Keep signs, units, original evidence, exact
  targets and existing positive citation checks.
- **R09** — Compare one explicit direction in matching applicant contexts,
  including uncited passages. Account for adjacent amounts and a/an. Exclude
  the JD. Uncited evidence cannot establish support.
- **R10** — Require at least one supported word outside the connector set.
  Short supported technical expressions remain reviewable.
- **Windows offline verification** — 455 baseline tests passed in 16.74 s.
  After revision, 191 focused tests passed in 5.14 s and 505 full tests in
  17.55 s. pip check and all three Mock scenarios passed. In isolated DOCX
  sessions, only the supported item reached verification and approval. SAVE
  exported exactly that item. Declining left only unchanged inputs. Tests
  blocked network and SQLite access.

### Validation feature freeze

Heuristic expansion is frozen after R08–R10. Retain deterministic checks on
sources, claims, identifiers, authorization, integrity and approved-only output.
Critical correctness, privacy, authorization, safety and integrity defects
remain eligible for correction. Human factual review remains mandatory.

Different wording, implicit projects, mixed directions and ambiguous numbers
can still produce missed conflicts or false blocks. Connector checks cannot
assess writing quality. Defer general negation, synonyms, contribution and
cross-project attribution, arbitrary identifiers, heading/contact classification
and broader conflict resolution to future design and evaluation. Task 010
should align native PDF understanding, structured career evidence and review,
and authorized Phase B persistence. No additional layout parsing is planned.

## Task 004 — Core Mock Workflow

Run `.\.venv\Scripts\python.exe -m career_assistant` from the repository root.
The default scenario shows one evidence-backed replacement. Use
`--scenario mismatch` or `--scenario adequate` for two explained no-edit outcomes.

- The CLI supplies immutable synthetic inputs to `run_analysis`. The workflow
  accepts an `AIService` protocol implementation and a separate review callable.
  A future file loader can supply the same `AnalysisInput` model.
- Pydantic checks input and response structure, finite numeric scores in
  [0, 100] without coercion, and mutually exclusive analysis outcomes.
  Reference checks resolve IDs against resume passages and confirmed facts,
  verify the original passage and require evidence for conclusive statuses.
- Mock scores, statuses and semantic review verdicts are predefined. Only an
  exact input and response pair can reuse its review. Unsupported or uncertain
  verdicts block display. An explicit one-year SQL total establishes a gap.
  A single one-year project leaves total experience unknown.
- These cases demonstrate review enforcement and attribution boundaries.
  They cannot infer meaning, assess new claims or measure real scoring quality.
  The original demonstrations remain non-interactive and do not write history.

## Task 005 — File Input, User Review and Persistence

Use the [isolated PowerShell demonstration](DEMO.md#main-presentation).

- The generator creates default, mismatch and adequate examples without replacing
  existing scenarios. Each workspace owns its input, data and output directories.
- DOCX checks cover 5 MiB compressed, 20 MiB expanded, 256 entries, unsafe paths,
  macros and unsupported layouts. Simple paragraphs and bullets retain their
  exact text. Headings and paragraph indices are tracked separately from IDs.
  The existing fixtures expect Work Experience. JD matching normalizes line
  endings and removes only trailing newlines. TXT and JSON limits are 256 KiB
  and 1 MiB. The English JD screen combines role, recruiting and task signals
  or a short title with a structured description. Unusual postings may fail
  the screen and unrelated text may pass. Analysis and semantic review remain
  limited to exact synthetic fixtures.
- Keep precedes viewing an edit. V opens review, R rejects and A requires YES
  to confirm all factual claims. Cancellation records no decision. No Suggestion
  and failed analysis have no review. Exit codes are 0 for success, 1 for errors,
  2 for argument errors and 130 for cancellation.
- SQLite stores snapshots and hashes in analysis_runs and at most one decision
  per run in reviews. Acceptance and pending output commit before publication.
  Recheck the three sources before exclusive TXT creation, verify the written
  bytes and record final resume integrity separately from output status.
  History checks pending paths, run identity and expected report bytes against
  the saved hash. Recovery never regenerates reports or restores source files.
  A failed final database update may leave integrity unverified.

## Checkpoint 1 Verification Results

| Stage | Result |
| --- | --- |
| 1. Offline Mock application tests | 274 passed in the configured environment and in an isolated source copy. |
| 2. Single live AI check | Not Run — deferred beyond Checkpoint 1 |
| 3. Live consistency check | Not Run — deferred beyond Checkpoint 1 |

Run from the repository root using the existing Python 3.14.7 environment.
The runner uses the current interpreter, disables pytest caching and gives
each invocation an unused temporary base. Each live stage requires separate
owner approval. See DESIGN.md §11.

```powershell
.\.venv\Scripts\python.exe scripts/run_tests.py
```

### Task 005 independent review revisions

- R01 and R02 — Compare canonical run-property bytes. Validate heading and
  body visibility through document defaults and paragraph and character style
  chains. Reject hidden, ambiguous, broken or cyclic references. Equivalent
  visual formatting with different XML may still be rejected conservatively.
- R03 and R04 — The Software Architect example reaches unsupported mock
  input. The cake sentence fails the JD screen. History accepts decimal IDs
  from 1 through 9223372036854775807. Invalid IDs exit 2 before SQLite opens.
- Isolated CLI rechecks preserved exact passage text for bold, 11 pt and
  identical multi-run formatting. Mixed formatting, inherited hidden text and
  a hidden heading character style produced zero reports. In separate default
  and multi-run examples, Accept generated one report and Reject preserved
  it byte-for-byte. All input hashes remained unchanged. Task 005 passed
  240 tests and was accepted by the owner.

## Task 006 — Integration Testing and Demo Acceptance

- R05 reproduced three AttributeError cases and one XPathEvalError. Valid XML
  syntax alone cannot establish the required package structure. Validate
  typed roots, document body, relationships and content mappings before
  python-docx loads the package. Unrelated programming errors still surface.
- 2026-12-27 — 240 retained tests plus 34 new cases passed. These include
  cross-process report failure and pending recovery, stale but readable DOCX,
  inflated claims, file score boundaries and runner isolation.
- Level 1 used the existing Windows environment. Level 2 used a Git archive
  of `48ce69f` plus the Task 006 changes, with imports verified in the copy.
  Both ran offline. Level 3 fresh installation is deferred.
- R06–R08 — Verified the documented operational commands in Windows PowerShell
  5.1. The main rehearsal took 1.82 seconds with scripted responses, excluding
  preflight. The estimated human presentation is 5–8 minutes. The isolated
  six-run check left nine input hashes unchanged and one accepted TXT.
- Each CP1 criterion has technical evidence in [ACCEPTANCE.md](ACCEPTANCE.md).
  Recovery assumes one active CLI. Failed writes may leave partial files,
  local snapshots are plaintext and hash checks cannot prevent concurrent
  external changes. Continue using synthetic data only.

## Task 006 Final Review

- **Automated verification** — The owner reported 274 passing tests in 11.09 s.
  Codex reviewed the ten candidate files and reran the offline runner with
  274 passing tests in 10.50 s. This follow-up review is separate from
  independent code review.
- **Owner-confirmed UAT** — The owner accepted an edit after explicitly
  confirming its factual claims, generated and inspected the TXT report,
  rejected the suggestion with identical inputs, verified the existing
  report remained intact and retrieved both decisions in history.
- **Coverage boundary** — These checks provide direct owner evidence for
  parts of CP1-06 and CP1-07. All nine criteria have offline technical
  evidence. Full manual coverage was not confirmed for
  input and score boundaries, warnings and evidence, Keep, no-suggestion
  outcomes, failed output and recovery, and source integrity under external
  changes. Report integrity and original input hashes are separate checks.
- **Demo readiness** — No known blocker for the synthetic demo in the
  configured environment. The [demo script](DEMO.md#main-presentation)
  checks file integrity. A separate rehearsal confirmed Keep also leaves
  the report intact, so check run 2 in history for Reject. Human presentation
  duration remains an estimate. Fresh dependency installation is deferred.
- **Closure** — The owner reported completion of the independent review of
  Task 006 application changes and core demo workflows, confirmed mentor
  acceptance and formally accepted Task 006 and Checkpoint 1 within the
  Offline Mock Demo scope.
