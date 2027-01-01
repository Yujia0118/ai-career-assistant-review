# Checkpoint 1 technical verification and acceptance

**Accepted scope** — Task 006 and Checkpoint 1, Offline Mock Demo, committed as `43caf1a`.

**Technical verification on 2026-12-27** used `48ce69f` plus the Task 006 working
changes, local synthetic inputs and predefined mock responses. The results
below describe that candidate. No post-commit test run is claimed here.
The approved criteria are in [DESIGN.md §12](DESIGN.md#12-checkpoint-1-acceptance-criteria).

## Decision record

| Stage | Status | Evidence or owner action |
| --- | --- | --- |
| Implementation | Complete | Task 006 A–E implemented within Checkpoint 1. |
| Automated verification | Passed | All 274 tests passed in the project and isolated source copy. |
| Technical demo rehearsal | Passed | Codex supplied scripted responses to Windows PowerShell and separate CLI processes. |
| Independent review | Complete | The owner reported completion of the independent review of Task 006 application changes and core demo workflows. |
| Owner-operated UAT | Partial | The owner confirmed factual claims, accepted an edit, inspected the TXT report, rejected the same suggestion with identical inputs, checked that the report stayed intact and retrieved both decisions in history. |
| Mentor acceptance | Accepted | The owner confirmed that the mentor reviewed and accepted the Offline Mock Demo. |
| Final owner acceptance | Accepted | The owner formally accepted Task 006 and Checkpoint 1 within the Offline Mock Demo scope during Task 007 approval. |

All nine criteria have technical evidence. Direct owner checks cover parts
of CP1-06 and CP1-07. The manual checks in the matrix describe how to repeat
the scenarios. Full manual execution by the owner was not confirmed.
Fresh installation and live AI verification remain deferred.

## Evidence and reproduction

Windows PowerShell 5.1, Python 3.14.7, pytest 9.2.0, python-docx 1.2.0,
lxml 6.2.1 and Pydantic 2.14.4. Run either command block from the repository
root in a fresh PowerShell session with the configured project environment.

```powershell
.\.venv\Scripts\python.exe scripts/run_tests.py
```

The direct equivalent below uses a unique, unused base. pytest can empty an
existing base, so never reuse a path containing files. The direct command may
leave the temporary directory behind.

```powershell
$base = Join-Path $env:TEMP ("career-tests-" + [guid]::NewGuid())
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp="$base" .\tests
```

- **Level 1:** 240 retained cases and 34 additions. Direct pytest passed in
  11.37 s. Two consecutive runner executions passed in 11.40 s and 11.14 s
  of pytest time. Neither left a new runner workspace. Runner tests simulate
  exit codes 0–5, setup and launch failures, unrelated files and a locked file.
- **Level 2:** Exported the 31 tracked files from `git archive 48ce69f` and
  overlaid only the listed Task 006 files. Checked the manifest and file
  bytes. No local environment, application data, Git metadata or caches were
  copied. Removed inherited `PYTHONPATH`, checked application and script
  imports in the copy, and used the existing interpreter externally.
  All 274 tests passed. Built-in scores were 75, 10 and 100. Generated nine
  files and verified the six runs below in a second empty workspace.
- **Level 3:** Fresh installation was deferred. No network or dependency
  installation was attempted. Level 2 reused the configured interpreter.
- **Rehearsal:** Read the operational PowerShell blocks from README and
  [DEMO.md](DEMO.md), skipping the explicitly unverified installation block.
  Ran them in sequence with profiles disabled. The main block took 1.82 s
  with automatic responses, including PowerShell startup and excluding tests.
  A separate run took 2.12 s. Checked directory and process environment
  restoration with both absent and pre-existing `PYTHONPATH`. The estimated
  human presentation duration is 5–8 minutes. No human UAT time was measured.
  In the source-only copy the interpreter argument must follow the closing
  brace on the same line. The first harness attempt split the command there.
  Correcting the invocation allowed the same block to run in the copy.

## CP1 traceability

Test references are relative to `tests/`. Implementation names refer to
`career_assistant/`. Each result describes observed technical behavior.
Use the main demo for normal cases. For cases marked **controlled**, inspect
the named tests and repeat them in isolation with synthetic data. The fault
injections do not add user-facing switches.

| ID | Implementation | Retained tests | Task 006 additions | Manual check and expected observation | Technical result |
| --- | --- | --- | --- | --- | --- |
| CP1-01 | documents, workflow, cli | test_documents.py, test_file_cli.py | `test_well_formed_but_invalid_docx_structure`, `test_invalid_package_stops_before_review` | Load the three examples. Try a table, unrelated JD, unsupported role and four malformed XML parts. Check errors and unchanged files, reports and history for invalid documents. | Pass. Supported examples ran. The cake sentence was invalid, Software Architect was unsupported. Four malformed roots exited 1 without traceback or new records. |
| CP1-02 | models, mock_ai_service, cli | `test_invalid_score`, `test_cli_displays_fixture_score_without_rounding` | `test_file_score_boundaries_and_warnings` | Check 75, 10, 100. **Controlled:** substitute 0 and 101. Expect 0 to display and 101 to fail validation. | Pass. Exact scores displayed. Invalid result blocked before review. |
| CP1-03 | cli, validation, models | `test_default_analysis_and_readable_evidence`, `test_conclusive_status_requires_evidence` | File boundary test also checks warnings and IDs | Inspect default hard and other requirements. Check R1, F2, SQL and AWS. | Pass. Python Supported, SQL Unmet, AWS Unknown. Hard warnings distinguish a known gap from missing evidence. |
| CP1-04 | review, cli, mock_ai_service | `test_interaction`, `test_no_suggestion` | Rehearsal and six-run sequence | Choose V and compare original, replacement, reason and R1/F1. Run mismatch and adequate. | Pass. One reviewable suggestion. Both no-change cases explained, without decisions or reports. |
| CP1-05 | validation, workflow, mock_ai_service | `test_invalid_suggestion_references`, `test_predefined_claim_reviews_with_resolvable_references` | `test_inflated_role_blocked_despite_valid_file_evidence` | **Controlled:** try a missing ID, participation rewritten as leadership and uncertain impact. | Pass. Reference and mock verdict failures prevented review. Valid IDs alone did not authorize the edit. |
| CP1-06 | review, workflow, reports | `test_same_files_accept_reject_keep_cancel`, `test_collision_reserves_another_path`, test_reports.py | File confirmation, failed-write and restart checks | Accept with YES, reject the same input, keep, cancel and inspect reports. **Controlled:** force a path collision. | Pass. One unchanged TXT, nine unchanged inputs, collision preserved the existing file. Only confirmed Accept can publish. |
| CP1-07 | storage, reports, cli | `test_clean_workspace_restart_and_reject`, `test_recover_only_expected_report_for_this_run` | `test_failed_report_is_retrievable_in_another_process`, `test_process_exit_before_final_commit_recovers_once` | Start a new history process. **Controlled:** block writing or stop after publication and recheck intact and changed files. | Pass. Accepted failures remained distinct. Valid pending output recovered once. Altered output failed. No regeneration. |
| CP1-08 | documents, workflow, validation | `test_embedded_instructions_never_select_a_response`, `test_analysis_failures_never_offer_review` | R05 checks and valid resave case | Append an instruction to the synthetic JD. **Controlled:** supply invalid results and stale inputs. | Pass. No instruction, invalid response or stale source authorized publication. |
| CP1-09 | documents, workflow | `test_source_changes_between_review_and_output`, `test_change_during_publication_is_reported` | `test_resaved_docx_with_identical_text_blocks_publication` | Compare SHA-256 on success and failure. **Controlled:** change only DOCX metadata while reviewing and attempt acceptance. | Pass. Input hashes stayed stable without external edits. A valid resave blocked stale output, preserved external bytes and required new analysis. |

## Observed six-run sequence

Each run used the same workspace and a new process. The default cases used
identical files. History and the first report were inspected after restart.

| Run | Scenario and input | Score | Decision or outcome | Output | Exit |
| --- | --- | ---: | --- | --- | ---: |
| 1 | default, V A YES | 75 | Accept | generated | 0 |
| 2 | default, V R | 75 | Reject | not_attempted | 0 |
| 3 | default, K | 75 | Keep | not_attempted | 0 |
| 4 | default, C | 75 | Cancelled, no decision | not_attempted | 130 |
| 5 | mismatch | 10 | No Suggestion | not_attempted | 0 |
| 6 | adequate | 100 | No Suggestion | not_attempted | 0 |

One TXT remained byte-identical after runs 2–6. Nine source hashes were
unchanged. In the main rehearsal the stored report hash matched the file,
SQLite integrity returned `ok` and the foreign key check returned no rows.

## Defects, fault checks and limits

- R05 was reproduced by replacing each listed part with well-formed
  `<unexpected/>` in separate synthetic archives. Before the fix, document,
  package relationships and content types raised AttributeError. Styles raised
  XPathEvalError. After the fix all four issued a DOCX structure error.
  Existing history and output were also tested. Independent TypeError and
  AttributeError propagation checks protect the R01 boundary.
- Controlled checks covered a database save failure before publication (no
  report), blocked output (accepted/failed) and a final update failure
  (pending recovered to generated with integrity unverified).
- R06 and R07 are covered by the tested demo commands and preflight checklist.
  R08 is tracked in the decision record above. T006-01–04 cover document
  handling, 05–08 the runner and regressions, 09–14 the matrix, 15–16 source
  reproducibility, 17–19 documentation and rehearsal, and 20 scope controls.
- DOCX checks cover the supported subset and do not implement full OOXML
  validation. Mock judgments and the English JD heuristic have limited scope.
  Local snapshots are plaintext. Use synthetic data and a single active CLI.
  A late external change may invalidate an already written report. A failed
  write can leave a partial file. History recovery never overwrites it.
