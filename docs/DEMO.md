# Offline Mock Demo

**Audience:** mentor and project owner. Allow an estimated 5–8 minutes for a
human presentation after setup and tests. Automated execution time is recorded
separately in [the verification record](ACCEPTANCE.md).

## Environment setup

Open a fresh **Windows PowerShell 5.1** session at the **source directory**,
the repository root containing `requirements.txt`, `scripts` and
`career_assistant`. Each operational block below starts there and can be
pasted as a whole. No activation, saved variables or administrator rights are
needed with the configured project interpreter.

**Optional fresh installation — not independently executed.** Skip this block
for an existing environment. Only in a new checkout with no `.venv`, after
permission to install dependencies and use a package index if necessary, use
a Windows Python launcher with Python 3.14 available. The tested version was
3.14.7. Installing packages may require network access.

```powershell
if (Test-Path -LiteralPath .\.venv) { throw 'Keep the existing environment.' }
py -3.14 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Environment creation failed.' }
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

## Pre-demonstration checklist

Run this preflight at the source directory **before** the presentation.

```powershell
& {
    $python = (Resolve-Path -LiteralPath .\.venv\Scripts\python.exe -ErrorAction Stop).Path
    & $python -B -c "import sys, docx, lxml, pydantic, pytest; print(sys.executable, sys.version)"
    if ($LASTEXITCODE -ne 0) { throw 'Check the environment and dependencies.' }
    & $python .\scripts\run_tests.py
    if ($LASTEXITCODE -ne 0) { throw 'Resolve test failures before presenting.' }
}
```

- [ ] Confirm the printed interpreter belongs to this checkout and all tests pass.
- [ ] Use the next block to create a **new isolated workspace**. Note its printed path.
- [ ] Confirm three generated scenario folders and nine synthetic files.
- [ ] Confirm empty history and no prior reports at the first prompt.
- [ ] Use only the generated documents. No credentials or personal data are needed.
- [ ] Have the sequence ready: Accept, inspect TXT, Reject, mismatch, history, hashes.

## Main presentation

Copy the entire block at the **source directory**. At the first two prompts,
enter **V**, then **A**, then **YES** at the confirmation prompt. Inspect the
printed report. At the next review enter **V**, then **R**. Mismatch needs no
answer. The script checks the results expected for this specific sequence.

The default interpreter is the project's existing `.venv`. For a source-only
copy without a local environment, pass the absolute path to a configured
Python executable as a quoted argument on the same line as the final closing
brace of the main block. Preflight the source copy with that interpreter too.

The source contains the Python modules. The **workspace** holds only this
demonstration's inputs, SQLite history and reports. The block restores the
working directory and process `PYTHONPATH` on exit. It leaves the workspace
available for later inspection. Repeat with a new block invocation to start
from an empty history without removing previous results.

```powershell
& {
    param([string]$Interpreter = '.\.venv\Scripts\python.exe')
    $ErrorActionPreference = 'Stop'
    $source = (Get-Location).Path
    $python = (Resolve-Path -LiteralPath $Interpreter).Path
    if (!(Test-Path -LiteralPath .\scripts\generate_demo_data.py)) { throw 'Start at the source root.' }
    $previousPath = $env:PYTHONPATH
    $workspace = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("career-demo-" + [guid]::NewGuid()))
    Write-Host "Workspace: $($workspace.FullName)"
    Push-Location -LiteralPath $workspace.FullName
    try {
        $env:PYTHONPATH = $source
        function Invoke-CareerModule {
            & $python -B -m @args
            if ($LASTEXITCODE -ne 0) { throw "Command stopped with exit code $LASTEXITCODE." }
        }
        function Invoke-CareerScenario([string]$Name) {
            $folder = "input/demo/$Name"
            Invoke-CareerModule career_assistant run --resume "$folder/resume.docx" --jd "$folder/job.txt" --facts "$folder/confirmed.json" --mode mock
        }
        Invoke-CareerModule scripts.generate_demo_data
        $before = @(Get-ChildItem -LiteralPath input -File -Recurse | Get-FileHash -Algorithm SHA256)
        if ($before.Count -ne 9 -or (Test-Path output) -or (Test-Path data)) { throw 'Unexpected workspace contents.' }
        Write-Host 'Nine synthetic inputs. No prior data or reports.'
        Invoke-CareerModule career_assistant history

        Invoke-CareerScenario default
        $reports = @(Get-ChildItem -LiteralPath output -File)
        if ($reports.Count -ne 1) { throw 'Expected one accepted report.' }
        $report = $reports[0].FullName
        $digest = (Get-FileHash -LiteralPath $report -Algorithm SHA256).Hash
        Get-Content -LiteralPath $report -Encoding UTF8

        Invoke-CareerScenario default
        Invoke-CareerScenario mismatch
        Invoke-CareerModule career_assistant history
        Invoke-CareerModule career_assistant history --id 1

        $after = @(Get-ChildItem -LiteralPath input -File -Recurse | Get-FileHash -Algorithm SHA256)
        if (Compare-Object $before $after -Property Path,Hash) { throw 'Input changed.' }
        if (@(Get-ChildItem -LiteralPath output -File).Count -ne 1 -or
            (Get-FileHash -LiteralPath $report -Algorithm SHA256).Hash -ne $digest) {
            throw 'Unexpected report change.'
        }
        Write-Host 'All nine inputs unchanged. One unchanged report.'
    }
    finally {
        $env:PYTHONPATH = $previousPath
        Pop-Location
    }
}
```

## What to show

| Approximate time | Demonstration and observable result |
| --- | --- |
| 0–1 min | Explain the generated DOCX, TXT and JSON. Point out the offline label and empty history. |
| 1–2 min | Show the 75/100 estimate. Python is supported, SQL has a known gap and AWS evidence is missing. |
| 2–4 min | View the original, replacement, reason and R1/F1 sources. Confirm the claims. Inspect the separate TXT and SHA-256. |
| 4–5 min | Reject the identical suggestion. The accepted report stays unchanged. |
| 5–6 min | Mechanical engineering scores 10/100. The explanation justifies No Suggestion. |
| 6–7 min | Each history command runs in a new process. Show run 1 accepted/generated, run 2 rejected without output and run 3 with no decision. Check the nine hashes. |

The application actually parses files, resolves evidence IDs, checks authorization,
writes local history and verifies report bytes and source integrity. Scores,
requirement judgments, replacement wording and claim reviews come from exact
synthetic fixtures. They cannot measure hiring probability or analyze arbitrary
documents. The source DOCX and confirmed JSON remain unchanged.

## Troubleshooting

- **Missing interpreter or import** — Return to the source root and check the
  configured virtual environment. Paste the complete block so the source is on
  the module search path while the workspace is active.
- **Access denied** — Use the runner and a writable Windows temp location.
  A locked temporary directory can produce a cleanup warning. Leave existing
  test directories, application data and permissions untouched.
- **Unsupported example** — Start a new workspace. The generator protects
  existing scenarios. Simple single-column documents and exact fixture text
  are required. The English job screen is heuristic.
- **Wrong choice or cancellation** — C cancels with code 130. The scripted
  checks assume the sequence above. Restart the block for a clean rehearsal.
- **Report failure** — Inspect the printed workspace and history. A saved
  Accept can have failed output. A later history command checks pending
  records. Use one CLI at a time and keep the displayed workspace path.
