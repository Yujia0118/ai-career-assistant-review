# AI Career Assistant — Checkpoint 2 Technical Design

## 1. Scope and authority

Task 008 approved D01–D12 with R01–R05 for design only (400b963).
Task 009 implemented the single text request offline (b522ada). Task 010
amends this contract following two real preview failures and three semantic
risks. Task 011 authorizes offline implementation only.

| Task 010 mapping | Decision and reason |
| --- | --- |
| D01–02 | Retain the design location, modular monolith and AIService for compatibility. |
| D03–06 | Revise session ownership, provider, input and evidence to avoid repeated imports and dependence on layout extraction. |
| D07–09 | Revise review, transmission and cost controls for untrusted native quotes and multiple separate requests. |
| D10 | Revise consent granularity and defer implementation to Phase B. |
| D11 | Revise job order and multiplicity. Retain English CLI, picker and manual paths. |
| D12 | Retain approved-only output, strengthen revision and job isolation. |
| CPA-01, 06, 07, 13 | Retain Mock regression, consent, privacy and export protections. |
| CPA-02–05, 08–12, 14–15 | Revise for native inputs, staged requests, session review, quality and stale decisions. |
| CPB-01–03, 05–07, 09–10 | Retain and defer to Phase B. |
| CPB-04, 08 | Revise restart semantics and job differentiation, defer to Phase B. |

**D01 — Design references.** The owner authorized this separate document
as an exception to the design location convention.

| Document | Use |
| --- | --- |
| [DESIGN.md](DESIGN.md) | Checkpoint 1 design, inherited architecture and verification stages |
| DESIGN_CP2.md | Technical decisions and acceptance criteria for Checkpoint 2 Phases A and B |
| [ROADMAP.md](ROADMAP.md) | Product priorities, minimum scenario and deferred capabilities |
| [PROGRESS.md](PROGRESS.md) | Current task, verification evidence, owner acceptance and next authorization |

## 2. Existing constraints

The Mock file workflow opens SQLite, saves plaintext input snapshots even
on some failures and cancellations, and supports one review per run.
Pending report recovery depends on exact Mock fixtures. Keep this path
for synthetic data only. Personal analysis must never enter it.

## 3. First usable workflow

**D11 — English CLI.** Offer a separate personal entry point. Always accept
manual paths, including when the optional Windows tkinter picker is unavailable.

1. 011-A accepts one PDF or supported DOCX resume and 0–10 PDF, supported
   DOCX or UTF-8 TXT stories. A JD may be entered first but never reaches
   extraction. Inspect sources, separately authorize counting and generation
   for native input, then review evidence and correct the session profile.
2. 011-B accepts pasted English JD text or UTF-8 TXT. Keep original text
   and line references. Request clarification for incomplete postings. Keep
   job-only supplements, edits, decisions and consent out of subsequent jobs.
3. Analyze A and an unseen B in one process. Review, optionally export and
   start another job without reimport. A failed job preserves valid evidence.

Privacy, consent and evidence checks apply from the first working version.
Phase B adds reuse after restart to complete the [minimum scenario](ROADMAP.md#42-minimum-end-to-end-acceptance-scenario).

## 4. Architecture

**D02 — Keep the modular monolith and AIService.** Preserve MockAIService,
existing CLI commands, data contracts and regression runner. Keep provider
details behind the service interface. Generalize the protocol only if
distinct input and result types require it for type safety.

**D03 — Personal workflow.** The personal workflow owns consent and
session state. Reuse file checks, evidence rules, hashing and safe output
logic where their semantics match. Extract shared functions as needed.
Keep Mock fixture selection, history and recovery out of personal analysis.

## 5. Local extraction and evidence

**D05 — Standalone preview and native choice.** Preserve offline preview
without a JD, network or key. Offer native PDF independently of layout
success. Structural, resource, encryption or integrity failures block use.
A layout failure alone can stop preview without stopping native processing.
Never switch routes automatically. No new layout rules or OCR.

Bound each PDF to 8 MiB and 30 pages, total 40 pages, all materials 20 MiB.
Keep DOCX limits (5 MiB compressed, 20 MiB expanded, 256 entries), TXT
256 KiB and local extraction 120,000 characters and 2,000 passages per
source. Flag partial coverage. Do not silently truncate or trust instructions.

**D06 — Source identity.** Keep immutable source bytes, role, digest, revision,
exact quote, page/paragraph/line and opaque ID. Keep base resume distinct
from profile. Review candidate facts with project, actor, polarity, uncertainty,
inference and conflicts. Check native quotes against the original. Group
ordinary facts. Individually check figures, dates, titles, ownership and
inferred skills. Confirm corrections separately with original, basis, scope
and revision intact. Rejection, disputes and skips supply no positive support.
Job results and decisions bind to a job and profile revision.

**Task 013 — Location references.** Bind COUNT and EXTRACT to the same
source map. For each native PDF include its ID, transmitted synthetic
filename, one-based page range and coverage count. For text include the ID
and count, keeping passage IDs in the input. Require one coverage row per
location. Many candidates may share a page. Resolve only exact, unique
native filename aliases before checking duplicates or assigning evidence
IDs. Warn on each alias and identical coverage duplicate. Keep candidates
separate. Reject invalid references or conflicting statuses. Warn about
missing coverage and exclude all locations without a read status.

## 6. OpenAI integration and cost

**D04 — Provider adapter.** Use the official OpenAI Python SDK and Responses
API with a configurable model. Read the API key from the environment only
for live use. Verify Pydantic structured output support. Validate completed
responses locally. Distinguish refusals, incomplete or invalid responses,
authentication failures, quota or rate limits and network errors from a
successful analysis that recommends no changes.

**D09 — One authorized request at a time.** Use a frozen snapshot with
identical instructions, input, detail and schema for the count and generation.
[Counting](https://developers.openai.com/api/docs/guides/token-counting)
is [free](https://help.openai.com/en/articles/4936856-understanding-and-counting-tokens)
but transmits the complete files. Authorize it separately. Discard stale counts.
Never price PDFs by text bytes. Estimate text-only requests locally including
schema and framing. Apply current Standard short rates to input and capped
output. Block missing, stale, oversized and over-budget requests. Reserve
each attempt against both per-request and session estimates, including
ambiguous failures. Estimates cannot guarantee billing limits.

Preview the full outgoing content, provider, model, scope, token limits,
estimated cost and retention notice. Require explicit approval for that
exact request. Allow one concurrent request, zero automatic retries and no
automatic model fallback. Repeat preview and approval after any request
or cost change and before every manual retry.

**Task 012 — Extraction limits.** Cap output at 25,000 tokens for session
EXTRACT and 6,000 for JOB. Omit the cap from COUNT. Before counting, check
that both budgets cover one input token and the full extraction cap. Check
the counted estimate again before SEND. Show the read inactivity timeout
before approval. The SDK and HTTP client allow 300 seconds for EXTRACT reads
and 90 seconds for all other reads, connects, writes and pool waits. These
settings impose no overall deadline.

Report the stage, elapsed time and typed timeout cause or unknown. A received
incomplete response can supply a reason such as `max_output_tokens`. Either
failure may incur charges. Never recover partial output or expose raw errors.
Report available input, output and total tokens. Reasoning is a subset of
output. Mark missing usage as unknown.

## 7. Privacy and consent

**D08 — In-memory Phase A.** Keep transmission, persistent storage, factual
confirmation and edit approval independent. No decision implies another.
Without storage consent, keep personal content out of history, databases,
logs, temporary artifacts and exports on success, failure and cancellation.
Avoid content-bearing command arguments, debug traces and raw exceptions.
Release session data on exit. OS paging and terminal scrollback fall outside
application control.

Use foreground generation with `store=False` and explicit cache mode without
breakpoints. Inline [PDF inputs](https://developers.openai.com/api/docs/guides/file-inputs)
include images, hidden text and metadata. Show actual local identity and scope,
send opaque names only. Avoid Files API objects and persistent conversations.
Disclose default monitoring up to 30 days, legal and safety exceptions,
file screening and uncertain count-specific retention. Never promise zero
retention. Recheck [controls](https://developers.openai.com/api/docs/guides/your-data)
before live use.

## 8. Recommendation review and output

**D07 — Individual review.** Show job overview, candidate analysis, detailed
recommendations and summary. Trace requirements to JD lines. Contrast resume
visibility with verified applicant evidence. Separate Supported, Partial,
Unknown, Unmet and Disputed. Flag eligibility separately without guessing.
Allow stopping on severe mismatch. Lead with 3–5 valuable changes if justified,
allow fewer, none or expansion to 12. Require one unique verified body target,
exact original, English replacement, rationale, requirement, evidence and
priority. Preserve existing hard checks including numeric and vocabulary
gates. Block cross-project, attribution, negation and unverified targets.
Direction Only cannot become an edit. Distinguish gaps, justified no-change,
blocked proposals, cancellation and failure. Freeze Task 009 heuristics
except critical correctness, safety, privacy, integrity or consent fixes.

Require independent human verification against cited text before enabling
Accept. Block unsupported or uncertain claims even if the user wants to
accept. Derive review status only from user actions. Allow rejection,
skipping and cancellation. Verifying or accepting an edit never updates
confirmed career facts.

**D12 — Output.** Verify job, facts, targets, source hashes and revisions
before showing or exporting approved replacements. Invalidate stale decisions.
Obtain separate save consent. Write a new approved-only TXT, protect originals
and distinguish write failure from acceptance.

## 9. Phase B material reuse

**D10 — Separate local SQLite library.** Disclose the storage location,
protection and selected contents before saving. Keep authorized original
copies, IDs, roles, hashes and minimal consent metadata. Re-extract on use
and verify integrity. Reference stable sources in future fact records.
Keep the default resume separate from the career profile and Mock history.

Request separate choices for original copies and reviewed corrections.
Copies alone may require fresh review. Corrections without verifiable evidence
cannot support edits. Confirm replacement and removal, explain deletion limits
and preserve originals. Reuse grants no transmission authority. Protection
and schema require separate approval.

## 10. Verification and acceptance

Run synthetic offline tests in every phase with [the existing runner](../README.md#quick-start).
Mock the SDK and prohibit network access. Test denials, changed requests,
timeouts, retries, budget boundaries, refusals, malformed responses, inflated
claims and stale or ambiguous targets. Use unique synthetic markers to check
history, databases, logs, errors and temporary files after success, failure,
EOF, interruption and cancellation. Verify zero unauthorized requests.

Retain [DESIGN.md §11](DESIGN.md#11-testing-and-verification-strategy) history.
Schedule integrated independent review after offline verification. Then,
only with separate approval, check one synthetic PDF count, extraction and
job generation. Separately compare three fresh identical job generations
on fixed reviewed evidence, model and prompt, excluding feasibility results.
Extraction consistency requires its own plan. No automatic multiplication.
Private owner UAT and acceptance are separate. For illustration only, at
$1/$5 per million input/output, 30k/25k extraction ($0.155) plus two 15k/6k
jobs ($0.045 each) estimate $0.245 and four transmissions including the
count. This example grants no spending authorization.

### Phase A

| ID | Observable result |
| --- | --- |
| CPA-01 | Existing Mock commands and offline regressions pass. |
| CPA-02 | Independent preview stops safely on layout failure. Safe readable and layout-problem PDFs permit explicit native input. Supported DOCX still works. |
| CPA-03 | Zero to ten stories retain evidence, coverage and attribution. Review and correction precede reuse. |
| CPA-04 | Paste, irregular postings and TXT work with job isolation, recovery and same-session reuse. |
| CPA-05 | Each endpoint preview binds exact content, file identity, scope, retention, model, limits and costs. |
| CPA-06 | No request occurs without explicit authorization for that attempt. |
| CPA-07 | No unauthorized personal content persists on success, failure or cancellation. |
| CPA-08 | Separately authorized live native extraction and job analysis produce validated structured results. |
| CPA-09 | Four sections distinguish visibility, evidence, statuses and eligibility. Ranked edits include all D07 fields. |
| CPA-10 | Invalid references, ambiguous targets, unsupported claims and Direction Only cannot be approved. |
| CPA-11 | Independently verify facts and decide each edit. Revisions invalidate stale approvals. |
| CPA-12 | Explain justified no-change separately from missing information, blocks, cancellation and failure. |
| CPA-13 | Approved text is visible and separately exportable with explicit save consent. |
| CPA-14 | Preserve originals. Source, fact or job changes block stale output. |
| CPA-15 | Report usage per attempt when available. Fail safely and preserve valid session evidence. |

### Phase B

| ID | Observable result |
| --- | --- |
| CPB-01 | Explicit consent saves one default base resume. |
| CPB-02 | The user can save and incrementally add experience documents. |
| CPB-03 | Declining storage still permits temporary analysis. |
| CPB-04 | Reuse authorized copies after restart. Retain reviewed corrections only by independent choice. |
| CPB-05 | Users can replace and delete saved copies. Removed copies cannot be reused. |
| CPB-06 | Sources remain traceable and integrity failures block use. |
| CPB-07 | The second analysis requires new transmission authorization. |
| CPB-08 | Contrasting jobs change evidence, targets or priorities beyond wording. Similar jobs can justify similar outcomes. |
| CPB-09 | Materials, suggestions and accepted edits never automatically become confirmed facts. |
| CPB-10 | Original files and offline Mock behavior remain intact. |

For private UAT, the owner independently uses the two previously problematic
PDFs, JD A and a blind pasted English JD B in one process without developer
help, code or prompt changes. Verify evidence, decisions and originals.
Phase B additionally requires authorized restart and reuse.

## 11. Open decisions

Account access, provider behavior, actual cost, completeness, real attribution,
private UAT and Phase B protection, schema and deletion remain open.

## 12. Implementation sequence

Task 011 starts with a synthetic two-job rehearsal, then 011-A intake and
review followed by 011-B analysis and reuse. Both are Phase A. Maintain a
clearly labeled simulation for outages. Phase B remains deferred.
