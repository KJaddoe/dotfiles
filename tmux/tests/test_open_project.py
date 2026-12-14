#!/usr/bin/env python3
"""Tests for bin/open-project.

fzf and tmux are logging stubs on PATH, so the suite needs no terminal and no tmux server; the
window itself is opened through the real bin/tmux-workspace.
"""

import os
import unittest
from pathlib import Path

from stubs import TMUX, run, sandbox, tmux_calls

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "open-project"

FZF = """#!/bin/bash
cat >"$STUB_LOG/fzf-input"
[ -n "${FZF_PICK:-}" ] || exit 130
sed -n "${FZF_PICK}p" "$STUB_LOG/fzf-input"
"""


class OpenProjectTestCase(unittest.TestCase):
    """Base case providing stubs, a project root and a default environment."""

    def setUp(self):
        """Create the stubs and an empty project root."""
        self.tmp, self.log, stubs = sandbox(self, {"tmux": TMUX, "fzf": FZF})
        self.root = self.tmp / "projects"
        self.root.mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
            "STUB_LOG": str(self.log),
            "PROJECTS": str(self.root),
            "TMUX": "/tmp/fake,1,0",
            "FZF_PICK": "1",
        }

    def repo(self, relative, git_file=False):
        """Create a folder that looks like a git repo: a .git dir, or a .git file for a worktree.

        :return: path to the repo
        """
        path = self.root / relative
        path.mkdir(parents=True)
        if git_file:
            (path / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
        else:
            (path / ".git").mkdir()
        return path

    def run_script(self, *args, **env):
        """Run open-project with the default environment plus overrides."""
        return run(SCRIPT, *args, env=self.env, **env)

    def listed(self):
        """Return the relative paths the picker was offered, or None when fzf never ran."""
        path = self.log / "fzf-input"
        if not path.exists():
            return None
        lines = path.read_text(encoding="utf-8").splitlines()
        return [line.split("\t")[0] for line in lines]


class ListingTest(OpenProjectTestCase):
    """Which folders count as projects."""

    def test_repos_and_repo_free_top_level_folders(self):
        """Repos at any depth and repo-free top-level folders list; grouping folders do not."""
        self.repo("solo")
        self.repo("Client/web")
        self.repo("Client/api", git_file=True)
        self.repo("Org/Team/service")
        (self.root / "notes").mkdir()
        (self.root / "Org" / "Team" / "service" / "deep" / "x").mkdir(parents=True)
        self.run_script(FZF_PICK=None)
        self.assertEqual(
            sorted(self.listed()),
            ["Client/api", "Client/web", "Org/Team/service", "notes", "solo"],
        )

    def test_too_deep_repo_is_not_listed(self):
        """A repo four folders down is past the search depth, so its top folder lists instead."""
        self.repo("a/b/c/d")
        self.run_script(FZF_PICK=None)
        self.assertEqual(self.listed(), ["a"])

    def test_name_prefix_does_not_hide_a_folder(self):
        """A repo under Foobar/ does not count as being inside Foo/."""
        (self.root / "Foo").mkdir()
        self.repo("Foobar/repo")
        self.run_script(FZF_PICK=None)
        self.assertEqual(sorted(self.listed()), ["Foo", "Foobar/repo"])


class OpenTest(OpenProjectTestCase):
    """Picking a project opens it through tmux-workspace."""

    def test_pick_opens_window_named_after_the_folder(self):
        """The picked project gets a new window named after it, claude left and a shell right."""
        self.repo("Client/api")
        web = self.repo("Client/web")
        result = self.run_script(FZF_PICK="2")
        self.assertEqual(result.returncode, 0, result.stderr)
        new_window, split, send = tmux_calls(self.log)
        self.assertEqual(new_window[4:], ["-n", "web", "-c", str(web)])
        self.assertEqual(split[-1], str(web))
        self.assertEqual(send[3], "claude")

    def test_cancel_opens_nothing(self):
        """Escaping the picker exits 0 and opens no window."""
        self.repo("Client/web")
        result = self.run_script(FZF_PICK=None)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(tmux_calls(self.log), [])

    def test_empty_root(self):
        """No projects says so and never opens the picker."""
        result = self.run_script()
        self.assertEqual(result.returncode, 0)
        self.assertIn("No projects found", result.stdout)
        self.assertIsNone(self.listed())

    def test_help(self):
        """--help prints usage and exits 0."""
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage: open-project", result.stdout)


class RejectionTest(OpenProjectTestCase):
    """What must not work opens nothing."""

    def assert_refused(self, result, status, message=""):
        """Assert the exit status and message, and that neither fzf nor tmux ran."""
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertIsNone(self.listed())
        self.assertEqual(tmux_calls(self.log), [])

    def test_outside_tmux(self):
        """Outside tmux there is no session to open a window in."""
        self.repo("Client/web")
        self.assert_refused(self.run_script(TMUX=None), 1, "not inside a tmux session")

    def test_missing_root(self):
        """A project root that does not exist is reported."""
        self.assert_refused(self.run_script(PROJECTS=str(self.tmp / "nope")), 1, "does not exist")

    def test_unknown_option(self):
        """An unknown option exits 2."""
        self.assert_refused(self.run_script("--bogus"), 2)

    def test_shell_in_folder_names_is_not_executed(self):
        """Folder names are data: spaces and command substitutions stay literal."""
        odd = self.repo("Client/my app;$(touch pwned)")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.listed(), ["Client/my app;$(touch pwned)"])
        self.assertEqual(tmux_calls(self.log)[0][-1], str(odd))
        self.assertEqual(list(self.tmp.rglob("pwned")), [])


if __name__ == "__main__":
    unittest.main()
