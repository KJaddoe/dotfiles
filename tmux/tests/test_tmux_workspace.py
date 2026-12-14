#!/usr/bin/env python3
"""Tests for bin/tmux-workspace.

tmux is a logging stub on PATH, so the suite needs no tmux server and never touches a session.
"""

import os
import unittest
from pathlib import Path

from stubs import TMUX, claude_argv, run, sandbox, tmux_calls

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "tmux-workspace"


class WorkspaceTestCase(unittest.TestCase):
    """Base case providing the tmux stub, a project dir and a default environment."""

    def setUp(self):
        """Create the stub dir, the log dir and a project directory."""
        self.tmp, self.log, stubs = sandbox(self, {"tmux": TMUX})
        self.project = self.tmp / "my-project"
        self.project.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
            "STUB_LOG": str(self.log),
            "TMUX": "/tmp/fake,1,0",
        }

    def run_script(self, *args, cwd=None, **env):
        """Run tmux-workspace with the default environment plus overrides."""
        return run(SCRIPT, *args, env=self.env, cwd=cwd, **env)

    def calls(self):
        """Return the logged tmux calls."""
        return tmux_calls(self.log)


class NewWindowTest(WorkspaceTestCase):
    """Without -t a new split window opens in the directory."""

    def test_opens_named_split_window_with_claude(self):
        """The window is named after the folder, split, and claude starts on the left."""
        result = self.run_script(str(self.project))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.calls(),
            [
                [
                    "new-window",
                    "-P",
                    "-F",
                    "#{pane_id}",
                    "-n",
                    "my-project",
                    "-c",
                    str(self.project),
                ],
                ["split-window", "-h", "-d", "-t", "%9", "-c", str(self.project)],
                ["send-keys", "-t", "%9", "claude", "Enter"],
            ],
        )

    def test_name_option(self):
        """-n overrides the window name."""
        self.run_script("-n", "Dotfiles", str(self.project))
        self.assertEqual(self.calls()[0][5], "Dotfiles")

    def test_relative_dir_is_made_absolute(self):
        """tmux resolves -c against its own cwd, so a relative dir must not reach it."""
        self.run_script("my-project", cwd=self.tmp)
        self.assertEqual(Path(self.calls()[0][-1]).resolve(), self.project.resolve())

    def test_prompt_words_become_one_argument(self):
        """Words after the directory reach claude as a single prompt."""
        self.run_script(str(self.project), "Review", "this", "change")
        command = self.calls()[2][3]
        self.assertEqual(claude_argv(command, self.tmp), ["1", "Review this change"])


class ReuseTest(WorkspaceTestCase):
    """With -t the existing window is reused."""

    def test_reuses_window_and_restarts_shell_in_dir(self):
        """The target pane's window is renamed, its shell restarted in the dir, then split."""
        result = self.run_script("-n", "Dotfiles", "-t", "%3", str(self.project))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.calls(),
            [
                ["rename-window", "-t", "%3", "Dotfiles"],
                ["respawn-pane", "-k", "-t", "%3", "-c", str(self.project)],
                ["split-window", "-h", "-d", "-t", "%3", "-c", str(self.project)],
                ["send-keys", "-t", "%3", "claude", "Enter"],
            ],
        )

    def test_target_works_outside_a_client(self):
        """A tmux hook runs without TMUX set, so -t alone is enough."""
        result = self.run_script("-t", "%3", str(self.project), TMUX=None)
        self.assertEqual(result.returncode, 0, result.stderr)


class RejectionTest(WorkspaceTestCase):
    """What must not work opens nothing."""

    def assert_refused(self, result, status, message=""):
        """Assert the exit status, an optional stderr message, and that tmux never ran."""
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_dir(self):
        """A directory that does not exist is refused."""
        self.assert_refused(self.run_script(str(self.tmp / "nope")), 1, "is not a directory")

    def test_no_dir(self):
        """The directory argument is required."""
        self.assert_refused(self.run_script(), 2, "usage")

    def test_outside_tmux_without_target(self):
        """Without TMUX and without -t there is no session to open a window in."""
        self.assert_refused(self.run_script(str(self.project), TMUX=None), 1, "not inside")

    def test_unknown_option(self):
        """An unknown option exits 2."""
        self.assert_refused(self.run_script("--bogus", str(self.project)), 2)

    def test_option_missing_value(self):
        """-n and -t without a value are refused."""
        self.assert_refused(self.run_script("-n"), 1, "-n needs")
        self.assert_refused(self.run_script("-t"), 1, "-t needs")

    def test_shell_in_prompt_and_dir_is_not_executed(self):
        """Command substitutions in the prompt or dir name are text, never run."""
        odd = self.tmp / "a b;$(touch pwned1)"
        odd.mkdir()
        prompt = "$(touch pwned2); `touch pwned3`"
        result = self.run_script(str(odd), prompt)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls()[0][-1], str(odd))
        self.assertEqual(claude_argv(self.calls()[2][3], self.tmp), ["1", prompt])
        self.assertEqual(sorted(p.name for p in self.tmp.glob("pwned*")), [])


class HelpTest(WorkspaceTestCase):
    """--help documents the command."""

    def test_help(self):
        """--help prints usage and exits 0."""
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage: tmux-workspace", result.stdout)


if __name__ == "__main__":
    unittest.main()
