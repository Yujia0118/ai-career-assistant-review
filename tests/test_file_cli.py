import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from career_assistant import storage
from career_assistant.cli import main


def invoke_cli(*args, stdin=""):
    root = Path(__file__).resolve().parents[1]
    return subprocess.run(
        [sys.executable, "-m", "career_assistant", *args],
        env={**os.environ, "PYTHONPATH": str(root)}, input=stdin,
        capture_output=True, text=True, timeout=30,
    )


@pytest.mark.parametrize("part", [
    "word/document.xml", "word/styles.xml", "_rels/.rels", "[Content_Types].xml",
])
def test_invalid_package_stops_before_review(part, sources, run_cli, db, input_hashes):
    assert run_cli("V", "A", "YES") == 0
    report, = Path("output").iterdir()
    content = report.read_bytes()
    history = storage.history(db)
    broken = Path("input/invalid.docx")
    with ZipFile(sources.resume) as src, ZipFile(broken, "x") as dst:
        for name in src.namelist():
            dst.writestr(name, b"<unexpected/>" if name == part else src.read(name))
    before = input_hashes()
    proc = invoke_cli(
        "run", "--resume", broken, "--jd", sources.jd, "--facts", sources.facts, stdin="V\nA\nYES\n"
    )
    assert proc.returncode == 1
    assert "Invalid DOCX structure" in proc.stderr and "Traceback" not in proc.stderr
    assert "Suggested:" not in proc.stdout and "History saved" not in proc.stdout
    assert storage.history(db) == history
    assert list(Path("output").iterdir()) == [report] and report.read_bytes() == content
    assert input_hashes() == before


def test_clean_workspace_restart_and_reject(tmp_path):
    root = Path(__file__).resolve().parents[1]

    def invoke(module, *args, stdin=""):
        proc = subprocess.run(
            [sys.executable, "-m", module, *args], cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(root)}, input=stdin,
            capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        return proc.stdout

    invoke("scripts.generate_demo_data")
    paths = list((tmp_path / "input").rglob("*.*"))
    assert len(paths) == 9
    before = [sha256(path.read_bytes()).digest() for path in paths]
    folder = tmp_path / "input/demo/default"
    args = [
        "career_assistant", "run", "--resume", folder / "resume.docx",
        "--jd", folder / "job.txt", "--facts", folder / "confirmed.json", "--mode", "mock",
    ]
    assert "Report generated" in invoke(*args, stdin="V\nA\nYES\n")
    report, = (tmp_path / "output").iterdir()
    content = report.read_bytes()
    assert b"OFFLINE MOCK" in content and b"APPROVED REPLACEMENT" in content
    history = invoke("career_assistant", "history", "--id", "1")
    assert "accept | generated" in history and report.name in history
    assert "REJECT" in invoke(*args, stdin="V\nR\n")
    assert list((tmp_path / "output").iterdir()) == [report]
    assert report.read_bytes() == content
    assert "reject | not_attempted" in invoke("career_assistant", "history")
    assert [sha256(path.read_bytes()).digest() for path in paths] == before


@pytest.mark.parametrize("args", [
    ["run"], ["run", "--mode", "live"], ["history", "--id", "bad"],
    ["--scenario", "mismatch", "history"],
])
def test_argparse_errors(args, workspace):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2


def test_empty_history(workspace, capsys):
    assert main(["history"]) == 0
    assert "No saved runs" in capsys.readouterr().out
    assert main(["history", "--id", "100"]) == 1


def test_invalid_and_unrecognized_job(run_cli, sources, capsys):
    sources.jd.write_text("My grocery list", encoding="utf-8")
    assert run_cli() == 1
    assert "Invalid job description" in capsys.readouterr().err
    sources.jd.write_text("Product Manager\nRequires management skills.", encoding="utf-8")
    assert run_cli() == 1
    assert "Unsupported mock input" in capsys.readouterr().err


def test_unreadable_database_is_not_empty_history(workspace, capsys):
    Path("data").mkdir()
    Path("data/history.sqlite3").write_bytes(b"not a sqlite database")
    assert main(["history"]) == 1
    out, err = capsys.readouterr()
    assert "Database" in err and "No saved runs" not in out


@pytest.mark.parametrize("text,expected", [
    ("Software Architect\nDesign distributed systems. Must know Python and SQL.", "Unsupported mock input"),
    ("Librarian\nQualifications: Must have a library science degree.", "Unsupported mock input"),
    ("Hiring a data analyst with SQL skills.", "Unsupported mock input"),
    ("This cake requires two eggs.", "Invalid job description"),
    ("Cake recipe\nThis cake requires two eggs.", "Invalid job description"),
    ("Experience", "Invalid job description"),
    ("An assistant brought the cake.", "Invalid job description"),
])
def test_job_screen_distinguishes_invalid_from_unsupported(run_cli, sources, capsys, text, expected):
    sources.jd.write_text(text, encoding="utf-8")
    assert run_cli("V", "A", "YES") == 1
    out, err = capsys.readouterr()
    assert expected in err
    assert "Estimated match" not in out and not Path("output").exists()


@pytest.mark.parametrize("value", ["0", "-1", "9223372036854775808", "1.5", "1_0", "bad", "9" * 5000])
def test_invalid_history_id_never_opens_sqlite(workspace, capsys, value):
    with pytest.raises(SystemExit) as error:
        main(["history", "--id", value])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "integer from 1 to 9223372036854775807" in message
    assert "Traceback" not in message and not Path("data").exists()


@pytest.mark.parametrize("value", ["1", "9223372036854775807"])
def test_history_id_boundaries_are_valid_queries(workspace, capsys, value):
    assert main(["history", "--id", value]) == 1
    assert "Run not found" in capsys.readouterr().err


def test_failed_report_is_retrievable_in_another_process(sources, input_hashes):
    before = input_hashes()
    Path("output").write_bytes(b"existing")
    review = invoke_cli(
        "run", "--resume", sources.resume, "--jd", sources.jd, "--facts", sources.facts,
        stdin="V\nA\nYES\n",
    )
    assert review.returncode == 1 and "Report failed" in review.stderr
    history = invoke_cli("history", "--id", "1")
    assert history.returncode == 0 and "accept | failed" in history.stdout
    assert "Factual confirmation: YES" in history.stdout and "Error:" in history.stdout
    assert input_hashes() == before and Path("output").read_bytes() == b"existing"


@pytest.mark.parametrize("tampered", [False, True])
def test_process_exit_before_final_commit_recovers_once(sources, input_hashes, tampered):
    before = input_hashes()
    root = Path(__file__).resolve().parents[1]
    # Stop the synthetic child after exclusive publication but before transaction B.
    program = """
import sys
from career_assistant import storage
from career_assistant.cli import main
def interrupt(*args):
    sys.exit(89)
storage.finish_run = interrupt
sys.exit(main())
"""
    stopped = subprocess.run(
        [sys.executable, "-c", program, "run", "--resume", sources.resume,
         "--jd", sources.jd, "--facts", sources.facts],
        env={**os.environ, "PYTHONPATH": str(root)}, text=True, input="V\nA\nYES\n",
        capture_output=True, timeout=30,
    )
    assert stopped.returncode == 89, stopped.stderr
    db = storage.connect()
    try:
        assert storage.history(db)[0]["output_status"] == "pending"
    finally:
        db.close()
    report, = Path("output").iterdir()
    if tampered:
        report.write_bytes(b"externally edited")
    expected = report.read_bytes()
    status = "failed" if tampered else "generated"
    for _ in range(2):
        proc = invoke_cli("history")
        assert proc.returncode == 0, proc.stderr
        assert f"accept | {status} | integrity: unverified" in proc.stdout
        assert list(Path("output").iterdir()) == [report]
        assert report.read_bytes() == expected and input_hashes() == before
