# AI Career Assistant — Product Roadmap

## 1. Purpose and Document Status

This roadmap records the approved product direction and proposed delivery
sequence. Checkpoint 2 Phase A is in development. [DESIGN.md](DESIGN.md) remains the
approved reference for Checkpoint 1 and existing architecture decisions.

## 2. Product Vision

Make tailoring a resume easier than repeating the same work in ChatGPT.
Reuse career information under the user's control while keeping every
recommendation traceable to evidence.

## 3. Checkpoint 1 — Offline Mock Demo

### 3.1 Delivered Capabilities

The Windows CLI reads synthetic DOCX, TXT and JSON inputs, lets the user
review up to one edit, records SQLite history and can publish a separate
TXT report for an accepted edit.

### 3.2 Acceptance and Verification Boundaries

The mentor accepted the demo. The owner accepted Task 006 and Checkpoint 1
within that scope. The [acceptance record](ACCEPTANCE.md) documents the
274 tests that passed during Task 006, the independent review and partial
owner-operated UAT. Fresh installation and live AI checks remain deferred.

### 3.3 Retained Capabilities

Preserve the [offline demo](DEMO.md), deterministic `MockAIService` and
[regression workflow](../README.md#quick-start). Use synthetic data only
with the current CLI, which stores plaintext snapshots.

## 4. Checkpoint 2 — Personal Career Assistant

### 4.1 Product Objective

Help the user decide which truthful, concrete edits best address each job.

### 4.2 Minimum End-to-End Acceptance Scenario

1. Load a real PDF base resume and supporting material. Review the session
   profile against the originals. Extraction excludes the JD even if entered first.
   Preview and authorize each transmission, including token counting.
2. Analyze real JD A. Receive evidence-based replacements. Compare each original
   passage with the proposed text, rationale and cited source material.
   Accept or reject each edit independently.
3. Paste an unseen English JD B and repeat in the same process.
   The owner must complete both independently without re-import, developer
   intervention, code or prompt changes. This completes the Phase A scenario.
   For Phase B explicitly authorize saving selected materials and restart.
4. Reuse those materials without re-importing them. Provide a different
   real job description, preview the new request and authorize it.
5. Review the new proposals independently. Show how different job
   requirements change which experience to emphasize or which edits to
   prioritize. Verify that all original documents remain unchanged.

### 4.3 Minimum Delivery Target

Phases A and B together must demonstrate the complete scenario above.

### 4.4 Product Principles

Keep the user in control of data and edits. A JD describes employer needs.
Only evidence about the applicant can support claims about their experience.

## 5. Approved Product Direction

### 5.1 AI Integration

Use the OpenAI Responses API with API key authentication through `AIService`.
Keep credentials outside source control. Validate structured responses,
references and factual support before presenting edits.

### 5.2 Input and User Experience

Use an English-first interactive CLI. Prioritize PDF resumes and experience
documents, retain DOCX support and allow incremental imports. Offer a Windows
file picker where practical, manual paths and pasted or UTF-8 TXT JDs.
Offer native processing for any safe PDF independently of local preview.

### 5.3 Personal Career Information

Separate the default resume from the career profile. Track sources and
distinguish raw documents, candidate facts, confirmed facts and preferences.
Support session-only use. In Phase B request separate consent for copies
and reviewed corrections. Ask the user
to resolve conflicts. Never silently overwrite confirmed facts or promote
AI suggestions to facts. Allow correction and deletion.

### 5.4 Analysis and Scoring

Use shared job requirements and criteria for the Resume Match Score and
Candidate Match Score. Let AI propose weights dynamically. Validate weights
and calculate scores programmatically. Distinguish Supported, Unmet and
Unknown. Phase A also distinguishes Partial and Disputed without scores.
Show eligibility and hard-requirement warnings separately. Never
infer immigration or employment eligibility from missing information.

### 5.5 Resume Recommendations

Lead with 3–5 high-value edits when justified and allow review of more.
Explain when no change is warranted. Block unsupported or uncertain claims
even for temporary inputs. Apply only approved edits to a separate tailored
version. Preserve the base resume, source documents and integrity checks.

### 5.6 Privacy and User Control

Starting in Phase A, the application must keep four decisions independent.

- **Transmission** — Preview outgoing content, scope, retention and expected cost.
  Obtain explicit authorization for each analysis and any chargeable operation.
- **Storage** — Without explicit storage consent, never persist personal
  materials or their contents in application history, databases, logs or
  other local records, including on success, failure or cancellation.
- **Factual confirmation** — Require separate confirmation before adding
  or changing a confirmed career fact.
- **Edit approval** — Accepting a replacement authorizes only that edit.

Treat documents as untrusted data. Ignore embedded instructions and block
edits if the source has changed or the target is ambiguous.

## 6. Incremental Delivery Plan

Each phase must be independently runnable, testable and demonstrable.

### Phase A — Real AI Resume Analysis

011-A covers one resume, optional supporting documents and a reviewed
in-memory profile. 011-B adds independent jobs, evidence review and
accepted-only TXT. Both belong to Phase A. Demonstrate §5.6 without retention.

### Phase B — Reusable Personal Materials

Save only authorized materials. Demonstrate the second job analysis after
restart and explain the differences in recommendations.

### Phase C — Structured Career Profile

Import new evidence incrementally and let the user confirm, correct or
delete facts and resolve conflicts.

### Phase D — Dual Scoring and Clarification

Explain both scores, flag eligibility concerns and ask targeted questions
when evidence is missing.

### Phase E — Resume Generation and Interaction

Improve how users review approved edits and generate separate tailored versions.

### Phase F — Evaluation and Demonstration

Repeat the end-to-end scenario, evaluate recommendation quality and report
regressions, limitations and acceptance evidence.

## 7. Verification and Acceptance Strategy

Run synthetic offline regressions in every phase. From Phase A, check that
denied transmission prevents requests and that success, failure and cancellation
leave no personal content without storage consent. Verify evidence, individual
decisions and source integrity. Compare contrasting jobs in-session and
after authorized Phase B reuse. Rewording alone does not demonstrate
differentiation. Similar requirements can justify similar recommendations.

Live checks require separate authorization. Track implementation, offline
results, live results, owner-operated UAT and final acceptance separately.
Record deferred checks and implementation compromises at each phase.

## 8. Deferred Features and Long-Term Direction

- Multiple base resumes and automatic selection, semantic duplicate detection,
  intelligent conflict resolution with user confirmation, long-term preference
  learning and expanded user-controlled profile management.
- Multi-turn clarification, full resume restructuring, DOCX and PDF generation
  and original layout preservation.
- Graphical and web interfaces, multilingual support, distribution and
  open-source support.

## 9. Open Decisions and Known Constraints

Two owner PDFs failed Task 009 preview. Preserve local preview and the
validation freeze. Verify native input, attribution, account access, price
and real quality separately. Phase B protection and schema remain open.

## 10. Recommended Next Task

Task 011 has offline authorization only. Schedule integrated independent
review before any separately authorized live check. See [progress](PROGRESS.md).
