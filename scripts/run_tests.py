"""Run the full offline suite with a private, disposable pytest workspace."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    try:
        workspace = Path(tempfile.mkdtemp(prefix="career-tests-"))
    except OSError as exc:
        print(f"Cannot create a temporary test directory: {exc}", file=sys.stderr)
        return 1

    # pytest may empty an existing --basetemp. Give it an unused child of our directory.
    command = [
        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        f"--basetemp={workspace / 'pytest'}", "tests",
    ]
    try:
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(command, cwd=ROOT, env=env).returncode
    except OSError as exc:
        print(f"Cannot start pytest: {exc}", file=sys.stderr)
        return 1
    finally:
        # Never change permissions or let a Windows file lock mask pytest's exit code.
        try:
            shutil.rmtree(workspace)
        except OSError as exc:
            print(f"Warning: could not clean up {workspace}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
