# AI Career Assistant — Design Document

## 1. Document Purpose and Status

This document is the approved engineering design reference for this repository.
**Document status — approved.**

Section 6 records approved architecture decisions. Sections 3–5 and 7–12
define Checkpoint 1 requirements and acceptance criteria unless explicitly
marked as proposed or deferred. Sections 13 and 14 cover future work and open questions.
These requirements do not imply that any feature has been built or verified.

## 2. Project Overview

Job seekers repeatedly compare job descriptions with their experience and
tailor their resumes. AI Career Assistant helps them reuse confirmed career
facts, understand gaps and review evidence-backed edits. It prioritizes local
processing, accurate attribution, privacy and user control.

## 3. Development Scope

**Checkpoint 1 — Mock Demo** covers one offline CLI workflow with synthetic
data, a predefined mock analysis, at most one replacement suggestion, local
review history and a separate TXT report for an accepted edit.

| Input | Supported scope |
| --- | --- |
| One DOCX resume | Single column, normal paragraphs and simple bullet lists. Sections have recognizable headings such as Work Experience and Projects. Formatting is consistent within each target paragraph. |
| One TXT job description | Plain text describing the role and its requirements. |
| One JSON file | Confirmed career facts available as supporting evidence. |

Section 10 covers unsupported documents. Section 13 lists excluded features.

## 4. Core User Workflow

1. Load and validate all three inputs. Establish the original resume's file
   hash and identify the source text before review.
2. Request a job-fit analysis from the offline `MockAIService`. Validate the
   response before displaying it.
3. Show the estimated match score, requirement statuses, supporting evidence
   and missing information. Display hard requirements separately, with warnings
   that distinguish known gaps from missing evidence.
4. Let the user keep the current resume. When a replacement
   is justified, show the exact original text, suggested text, explanation and
   readable supporting evidence. The user may reject the edit. Before accepting
   it, the user must explicitly confirm that the evidence accurately supports
   every factual claim in the suggested text.
5. Save the analysis and applicable decision. Generate a separate TXT report
   only for an accepted edit that passes the safety checks. Show the actual
   output result. Make saved decisions accessible after restart.

### 4.1 Match score and requirement status

The estimated score ranges from **0 to 100 inclusive** and comes directly from
predefined synthetic test data. Do not implement a custom scoring algorithm.
The score does not represent a hiring probability.

| Status | Meaning |
| --- | --- |
| Supported | Evidence shows the applicant meets the requirement. |
| Unmet | Evidence establishes that the applicant falls short of the requirement. |
| Unknown | Available information is missing or inconclusive. Silence about a skill does not prove lack of experience. |

### 4.2 Outcomes and decisions

| Concept | Meaning |
| --- | --- |
| Analysis Outcome | A reviewable suggestion is available, or **No Suggestion** is justified and explained. |
| Review Decision | **Keep** leaves the resume as it stands without deciding on a specific edit. **Reject** declines a presented edit. **Accept** approves that edit only. |
| Output Status | Indicates whether a report was generated, failed or was never attempted. Acceptance alone cannot establish success. |

When an extreme mismatch, insufficient evidence or an already adequate
paragraph makes a change unjustified, explain why. Never force a rewrite or record
a rejection on the user's behalf. A failed analysis is an error, distinct
from a successful analysis with **No Suggestion**.

## 5. System Architecture

The CLI passes user input to the workflow and displays results. The workflow
coordinates the following responsibilities within one local Python application.

| Responsibility | Boundary |
| --- | --- |
| Document processing | Read inputs, identify source text and produce separate TXT output. |
| AI services | Supply analysis and candidate edits through the common interface. |
| Data models | Describe structured information exchanged between components. |
| Validation | Check structure, business rules and evidence before use. |
| Persistence | Save and retrieve local analysis, decision and output records. |

The workflow owns sequencing and user authorization. AI responses cannot
authorize changes or write files.

## 6. Architecture Decision Records

Each decision below is **Approved**. The consequences describe trade-offs
for Checkpoint 1.

### ADR-001 — AI Service Abstraction

The demo needs repeatable offline responses while preserving future provider
choice. Define `AIService` as a Python `Protocol` and implement `MockAIService`
first. Business logic depends on the protocol. This isolates provider-specific
behavior while leaving real provider compatibility unverified.

### ADR-002 — Data Modeling and Validation

Inputs and AI responses can be well formed yet misleading. Use Pydantic for
structured models and schema validation. Keep business rules and semantic
evidence review separate. Preserve the distinctions and attribution in
Section 7. Passing a schema check alone cannot establish a claim's truth.

### ADR-003 — Local Persistence

Review history must survive restarts. Use SQLite through Python's built-in
`sqlite3` module without an ORM. This keeps storage local and dependencies
small. The application remains responsible for handling database failures
and reporting file output accurately.

### ADR-004 — Modular Monolith

A single local application can support the full workflow. Separate the
responsibilities in Section 5 within one Python application to keep operation
simple. Maintain these boundaries as features evolve without introducing
additional services or speculative abstractions.

## 7. Data and Evidence Model

Keep original information, confirmed career facts, AI suggestions and user
decisions distinct. A job description states what an employer wants. It
cannot establish what the applicant has done.

Trace each proposed replacement to its original passage and each factual
claim to readable source evidence. Preserve who did the work and whose
results are described. For example, participation in a team project does
not establish leadership or sole responsibility for the team's results.

## 8. Validation and Safety

| Check | Required behavior |
| --- | --- |
| Schema validation | Check required fields, types and value constraints, including the score range. |
| Business rule validation | Reject unresolved evidence references, invalid review actions and edits targeting stale content. |
| Semantic evidence review | Check that cited content supports the claim and its attribution. Block known unsupported or uncertain claims even when the evidence ID exists. |

Never invent qualifications. User approval cannot override a block on known
unsupported or uncertain claims. Accepting an edit must never automatically
create or modify confirmed career facts. Fact changes require separate user
approval and are outside this checkpoint.

Process inputs locally without live AI calls. Treat documents as untrusted
data. Ignore embedded instructions and never execute document content.
Limit both the DOCX file size and the total expanded archive size. Reject
unsafe archive paths and macro-enabled content. Leave numerical limits and
implementation details to the document processing task.

Never overwrite the original resume. Recheck the source before applying an
accepted edit to the report. Compare the original file's hash before and
after processing to verify integrity. Report any mismatch.

## 9. Persistence and Output

Persist analysis records, review decisions and relevant output information
in SQLite. Keep saved decisions retrievable after restart, including an
accepted decision whose report failed. Write reports only within the managed
output directory. On a collision, use a unique path there and preserve the
existing file.

**Proposed CLI convention** — `python -m career_assistant history`

The command is a proposal. Its implementation and display format remain open.

## 10. Error Handling and Edge Cases

| Condition | Safe behavior |
| --- | --- |
| Missing, unreadable or invalid input | Explain the input problem and stop the affected workflow. |
| Complex tables, text boxes or unsupported formatting | Flag the limitation. Stop if the content cannot be read or targeted reliably. Never guess a replacement location. |
| Invalid AI response or unsupported claim | Block the invalid result or edit and explain the problem. |
| Changed file or stale target text | Stop the edit and require fresh analysis before applying a change. |
| Database failure | Report the failure and avoid claiming unsaved records are available. |
| Output collision or write failure | Protect existing files, report the output problem and distinguish it from the review decision. |

## 11. Testing and Verification Strategy

**Stage 1 — Offline Mock tests (Checkpoint 1)**

Use pytest with synthetic DOCX, TXT and JSON inputs and predefined mock
responses. Cover normal paths, edge cases, failures and regressions. Verify
saved history across a restart and compare original file hashes on success
and failure paths. On Windows, use `.\.venv\Scripts\python.exe -m pytest`
from the project root.

- Run Accept and Reject with identical supported inputs. Verify that only
  Accept can produce a report and that it requires factual confirmation.
- Reject empty or corrupt DOCX files.
- If the job description input is empty or contains unrelated content that
  does not describe a job, reject it and request a valid job description.
- If a valid job description has little in common with the applicant's
  experience, complete the analysis, explain the mismatch and allow a
  justified **No Suggestion** outcome. Verify that neither case produces
  unsupported edits.
- For unsupported layouts, verify a safe fallback or manual review without
  guessing the target. Check that output collisions use a unique path.
- Simulate invalid mock responses and service failures. Verify that errors
  block the affected edit and remain distinct from justified no-change outcomes.

Mock tests cannot establish real AI quality, scoring accuracy or general
semantic understanding. Both live stages are deferred beyond Checkpoint 1.

**Stage 2 — Single live AI check (deferred)**

Run one live AI check only with explicit owner approval.

**Stage 3 — Live consistency check (deferred)**

With separate owner approval, compare three live runs using identical inputs,
model and prompt. Do not reuse cached analysis results. Exclude the Stage 2
run from this comparison.

## 12. Checkpoint 1 Acceptance Criteria

| ID | Observable result |
| --- | --- |
| CP1-01 | Supported inputs complete offline analysis. Invalid or unsupported inputs follow Section 10 without unsafe edits. |
| CP1-02 | The displayed estimate matches the fixture, including 0 and 100. Out-of-range scores are rejected. |
| CP1-03 | Analysis shows evidence, gaps and all applicable statuses. Missing evidence yields Unknown. Hard requirements and warnings appear separately. |
| CP1-04 | A justified replacement shows all four review elements in Section 4. Extreme mismatch and justified no-change cases can finish with an explanation and no edit. |
| CP1-05 | Invalid references are rejected. Even with valid IDs, unsupported claims, inflated contributions and uncertain claims are blocked. |
| CP1-06 | Keep, Reject and No Suggestion produce no report. Accept produces a separate TXT report when all checks and writes succeed. Collisions preserve existing files. Confirmed facts remain unchanged. |
| CP1-07 | After restart, saved decisions remain accessible. A failed report is distinguishable from a successful one even when both edits were accepted. |
| CP1-08 | Embedded instructions have no effect. Invalid responses and stale content cannot authorize output. |
| CP1-09 | Without external changes, the original resume hash stays unchanged after successful and failed runs. If an external change is detected, warn the user, block the stale edit and require fresh analysis. Preserve the externally modified file. Never attempt to restore or overwrite it. |

## 13. Future Scope

Excluded from Checkpoint 1 are additional experience document uploads,
interactive career information entry, AI-assisted fact extraction and
confirmation, persistent career profiles, job posting URL retrieval, real AI
integration, DOCX export, and graphical or web interfaces.

## 14. Open Questions

- How should mock cases demonstrate semantic support and contribution attribution?
- How should ambiguous section headings and duplicate target passages be identified?
- How should storage and output failures be reconciled if only one operation succeeds?
- What information and layout should the proposed history command use?
- What should the TXT report contain, and how should it be named within the managed output directory?

Database schemas and implementation details remain undecided.
