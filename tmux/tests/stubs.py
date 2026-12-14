"""Shared fakes for the tmux/tests suites: logging command stubs and a claude argv probe."""

import shutil
import subprocess
import tempfile
from pathlib import Path

TMUX = """#!/bin/bash
for arg in "$@"; do printf '%s\\0' "$arg"; done >>"$STUB_LOG/tmux"
printf '\\n' >>"$STUB_LOG/tmux"
[ "$1" = new-window ] && echo '%9'
exit 0
"""


def sandbox(case, stubs):
    """Give a test case a temp dir, removed on cleanup, holding a log dir and installed stubs.

    :param case: the unittest.TestCase to register the cleanup on
    :param stubs: mapping of command name to script body
    :return: (temp dir, STUB_LOG dir, stub dir to put first on PATH)
    """
    tmp = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    log, stub_dir = tmp / "log", tmp / "stubs"
    log.mkdir()
    stub_dir.mkdir()
    install(stub_dir, stubs)
    return tmp, log, stub_dir


def install(directory, stubs):
    """Write each stub as an executable script in directory.

    :param directory: existing directory to put first on PATH
    :param stubs: mapping of command name to script body
    """
    for name, body in stubs.items():
        stub = Path(directory) / name
        stub.write_text(body, encoding="utf-8")
        stub.chmod(0o755)


def tmux_calls(log):
    """Return each logged tmux call as its argument list, or [] when tmux never ran.

    :param log: the STUB_LOG directory
    """
    path = Path(log) / "tmux"
    if not path.exists():
        return []
    return [line.split("\0")[:-1] for line in path.read_text(encoding="utf-8").splitlines()]


def run(script, *args, env, cwd=None, **overrides):
    """Run a script with env plus overrides, where an override of None unsets that key.

    :return: the completed process, with text output captured
    """
    merged = {key: value for key, value in {**env, **overrides}.items() if value is not None}
    return subprocess.run(
        [str(script), *args], env=merged, cwd=cwd, capture_output=True, text=True, check=False
    )


def claude_argv(command, cwd):
    """Run a typed `claude ...` command line with claude stubbed out.

    :return: the argument count followed by each argument claude would receive
    """
    return subprocess.run(
        ["bash", "-c", f'claude() {{ printf "%s\\n" "$#" "$@"; }}; {command}'],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
