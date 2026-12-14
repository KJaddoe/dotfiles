#!/usr/bin/env python3
"""Tests for bin/pr-review.

gh, fzf and tmux are replaced by stubs on PATH that log their arguments, so the suite needs no
network, no GitHub login and no tmux server; git is real, in throwaway repos with the global and
system config neutralised.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "pr-review"

URL = "https://example.test/owner-repo-change-7"
PR_LINE = f"Owner/Repo\t7\tFix the thing\tsomeone\t{URL}"

STUBS = {
    "gh": """#!/bin/bash
printf '%s|%s\\n' "$PWD" "$*" >>"$STUB_LOG/gh"
if [ "$1" = search ]; then
    cat "$STUB_LOG/prs"
elif [ "$1 $2" = "pr checkout" ]; then
    exit "${GH_CHECKOUT_STATUS:-0}"
elif [ "$1 $2" = "pr view" ]; then
    cat "$STUB_LOG/oid"
elif [ "$1 $2" = "pr diff" ]; then
    cat "$STUB_LOG/files" 2>/dev/null
    exit "${GH_DIFF_STATUS:-0}"
fi
""",
    "fzf": """#!/bin/bash
printf '%s\\n' "$*" >>"$STUB_LOG/fzf"
[ -n "${FZF_PICK:-}" ] || exit 130
sed -n "${FZF_PICK}p"
""",
    "tmux": """#!/bin/bash
for arg in "$@"; do printf '%s\\0' "$arg"; done >>"$STUB_LOG/tmux"
printf '\\n' >>"$STUB_LOG/tmux"
[ "$1" = new-window ] && echo '%9'
exit 0
""",
}

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


def git(*args, cwd):
    """Run git in cwd, failing the test on a non-zero exit."""
    subprocess.run(["git", *args], cwd=cwd, env=ENV, capture_output=True, check=True)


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


class PrReviewTestCase(unittest.TestCase):
    """Base case providing stubs, a clone root and a default environment."""

    def setUp(self):
        """Create the stub bin dir, the log dir and an empty clone root."""
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.log = self.tmp / "log"
        self.log.mkdir()
        stubs = self.tmp / "stubs"
        stubs.mkdir()
        for name, body in STUBS.items():
            stub = stubs / name
            stub.write_text(body, encoding="utf-8")
            stub.chmod(0o755)
        self.root = self.tmp / "Projects"
        self.root.mkdir()
        self.set_prs(PR_LINE)
        self.env = {
            **ENV,
            "PATH": f"{stubs}{os.pathsep}{ENV['PATH']}",
            "STUB_LOG": str(self.log),
            "PROJECTS": str(self.root),
            "TMUX": "/tmp/fake,1,0",
            "FZF_PICK": "1",
        }

    def set_prs(self, *lines):
        """Set what the stubbed `gh search prs` prints, one PR per line."""
        (self.log / "prs").write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")

    def make_clone(self, relative, origin="git@github.com:Owner/Repo.git"):
        """Create a git repo with one commit and the given origin below the clone root.

        :return: path to the repo
        """
        repo = self.root / relative
        repo.mkdir(parents=True)
        git("init", "-q", "--template=", cwd=repo)
        git("config", "user.name", "test", cwd=repo)
        git("config", "user.email", "test@example.com", cwd=repo)
        git("remote", "add", "origin", origin, cwd=repo)
        (repo / "file.txt").write_text("x\n", encoding="utf-8")
        git("add", "file.txt", cwd=repo)
        git("commit", "-q", "-m", "initial", cwd=repo)
        self.set_head(repo)
        return repo

    def set_head(self, repo):
        """Make the stubbed `gh pr view` report repo's current HEAD as the PR head."""
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo,
            env=ENV,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        (self.log / "oid").write_text(head, encoding="utf-8")

    def commit_symlink(self, repo, link, target):
        """Commit a symlink named link pointing at target in repo."""
        (repo / link).symlink_to(target)
        git("add", link, cwd=repo)
        git("commit", "-q", "-m", "link", cwd=repo)
        self.set_head(repo)

    def run_script(self, *args, **env):
        """Run pr-review with the default environment plus overrides; unset a key with None."""
        merged = {**self.env, **env}
        merged = {key: value for key, value in merged.items() if value is not None}
        return subprocess.run(
            [str(SCRIPT), *args], env=merged, capture_output=True, text=True, check=False
        )

    def calls(self, stub):
        """Return the logged calls of a stub, or an empty list when it never ran."""
        path = self.log / stub
        if not path.exists():
            return []
        text = path.read_text(encoding="utf-8")
        if stub == "tmux":
            return [line.split("\0")[:-1] for line in text.splitlines()]
        return text.splitlines()

    def checkouts(self):
        """Return the logged `gh pr checkout` calls."""
        return [call for call in self.calls("gh") if "|pr checkout" in call]


class HappyPathTest(PrReviewTestCase):
    """A picked PR with a matching clean clone opens the review window."""

    def test_checks_out_in_clone_and_opens_split_window(self):
        """The PR is checked out in its clone and a named, split window opens there."""
        clone = self.make_clone("Client/Repo")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.checkouts(), [f"{clone}|pr checkout 7 -R Owner/Repo"])
        new_window, split, send = self.calls("tmux")
        self.assertEqual(
            new_window,
            ["new-window", "-P", "-F", "#{pane_id}", "-n", "Repo#7", "-c", str(clone)],
        )
        self.assertEqual(split, ["split-window", "-h", "-d", "-t", "%9", "-c", str(clone)])
        self.assertEqual(send[:3], ["send-keys", "-t", "%9"])
        self.assertEqual(send[-1], "Enter")

    def test_claude_gets_the_review_prompt_as_one_argument(self):
        """The typed command hands claude the whole review prompt as a single argument."""
        self.make_clone("Client/Repo")
        self.run_script()
        command = self.calls("tmux")[2][3]
        self.assertEqual(claude_argv(command, self.tmp), ["1", f"Review pull request {URL}"])

    def test_https_remote_matches_case_insensitively(self):
        """An https origin in a different case still identifies the clone."""
        self.make_clone("Client/repo", origin="https://github.com/owner/repo")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.checkouts()), 1)

    def test_untracked_files_do_not_block(self):
        """Untracked files survive a checkout, so they do not refuse it."""
        clone = self.make_clone("Client/Repo")
        (clone / "scratch.txt").write_text("y\n", encoding="utf-8")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_second_pick_uses_that_pr(self):
        """The window is for the PR the picker returned, not the first one listed."""
        self.make_clone("A/Other", origin="git@github.com:Owner/Other.git")
        self.set_prs(PR_LINE, "Owner/Other\t3\tOther\tsomeone\thttps://example.test/other-3")
        result = self.run_script(FZF_PICK="2")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Other#3", self.calls("tmux")[0])


class EdgeCaseTest(PrReviewTestCase):
    """Nothing to do, or the user backs out: exit 0 and touch nothing."""

    def test_no_prs(self):
        """An empty review queue says so and never opens the picker."""
        self.set_prs()
        result = self.run_script()
        self.assertEqual(result.returncode, 0)
        self.assertIn("No pull requests await your review.", result.stdout)
        self.assertEqual(self.calls("fzf"), [])
        self.assertEqual(self.calls("tmux"), [])

    def test_picker_cancelled(self):
        """Escaping the picker exits cleanly without checking anything out."""
        self.make_clone("Client/Repo")
        result = self.run_script(FZF_PICK=None)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.checkouts(), [])
        self.assertEqual(self.calls("tmux"), [])

    def test_help(self):
        """--help prints usage and exits 0."""
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage: pr-review", result.stdout)


class RejectionTest(PrReviewTestCase):
    """What must not work: no checkout and no window."""

    def assert_refused(self, result, message):
        """Assert an exit 1 with the message, and that nothing was checked out or opened."""
        self.assertEqual(result.returncode, 1)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.checkouts(), [])
        self.assertEqual(self.calls("tmux"), [])

    def test_outside_tmux(self):
        """Outside tmux it refuses before calling GitHub."""
        result = self.run_script(TMUX=None)
        self.assert_refused(result, "not inside a tmux session")
        self.assertEqual(self.calls("gh"), [])

    def test_missing_root(self):
        """A clone root that does not exist is reported rather than searched."""
        result = self.run_script(PROJECTS=str(self.tmp / "nope"))
        self.assert_refused(result, "does not exist")

    def test_no_clone(self):
        """A PR with no local clone is refused."""
        self.assert_refused(self.run_script(), "no clone of Owner/Repo found")

    def test_same_name_other_owner_is_not_a_match(self):
        """A clone of a same-named repo under another owner is not used."""
        self.make_clone("Fork/Repo", origin="git@github.com:Someone/Repo.git")
        self.assert_refused(self.run_script(), "no clone of Owner/Repo found")

    def test_name_as_prefix_is_not_a_match(self):
        """A folder whose name merely starts with the repo name is not used."""
        self.make_clone("Client/Repo2", origin="git@github.com:Owner/Repo2.git")
        self.assert_refused(self.run_script(), "no clone of Owner/Repo found")

    def test_dirty_tracked_file_blocks_checkout(self):
        """Uncommitted changes to tracked files refuse the checkout."""
        clone = self.make_clone("Client/Repo")
        (clone / "file.txt").write_text("changed\n", encoding="utf-8")
        self.assert_refused(self.run_script(), "has uncommitted changes")

    def test_failed_checkout_opens_no_window(self):
        """A failed gh pr checkout stops before tmux is touched."""
        self.make_clone("Client/Repo")
        result = self.run_script(GH_CHECKOUT_STATUS="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.calls("tmux"), [])

    def test_unknown_option(self):
        """An unknown option exits 2 without calling GitHub."""
        result = self.run_script("--bogus")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.calls("gh"), [])

    def test_pr_changing_claude_config_is_refused(self):
        """A PR touching any file claude loads on start is never checked out or opened."""
        self.make_clone("Client/Repo")
        for path in (
            ".claude",
            "app/.claude",
            ".claude/settings.json",
            ".claude/hooks/x.sh",
            "app/.claude/settings.local.json",
            ".mcp.json",
            "CLAUDE.md",
            "src/CLAUDE.md",
            "CLAUDE.local.md",
            "claude.md",
            ".Claude/settings.json",
        ):
            with self.subTest(path=path):
                (self.log / "files").write_text(f"src/app.ts\n{path}\n", encoding="utf-8")
                result = self.run_script()
                self.assert_refused(result, "changes Claude config")
                self.assertIn(path, result.stderr)

    def test_lookalike_names_are_not_refused(self):
        """Files that merely contain the words still go through."""
        self.make_clone("Client/Repo")
        (self.log / "files").write_text(
            "docs/claude-notes.md\nmy.claude/x\nCLAUDE.md.bak\nmcp.json\n", encoding="utf-8"
        )
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_failed_diff_lookup_is_refused(self):
        """When the changed files cannot be listed, nothing is checked out."""
        self.make_clone("Client/Repo")
        result = self.run_script(GH_DIFF_STATUS="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.checkouts(), [])
        self.assertEqual(self.calls("tmux"), [])

    def assert_checked_out_not_opened(self, result, message):
        """Assert exit 1 with the message after the checkout ran, and that no window opened."""
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(len(self.checkouts()), 1)
        self.assertEqual(self.calls("tmux"), [])

    def test_head_moved_during_check_opens_nothing(self):
        """A push between the check and the checkout leaves a HEAD that was never checked."""
        self.make_clone("Client/Repo")
        (self.log / "oid").write_text("0" * 40 + "\n", encoding="utf-8")
        self.assert_checked_out_not_opened(self.run_script(), "moved while it was being checked")

    def test_tracked_config_symlink_opens_nothing(self):
        """A committed symlink named like Claude config can redirect it to PR-controlled files."""
        for link in (".claude", "CLAUDE.md", ".mcp.json", "sub/.Claude"):
            with self.subTest(link=link):
                self.setUp()
                repo = self.make_clone("Client/Repo")
                (repo / "tools").mkdir()
                (repo / "tools" / "x").write_text("x\n", encoding="utf-8")
                (repo / link).parent.mkdir(parents=True, exist_ok=True)
                target = "../tools" if "/" in link else "tools"
                self.commit_symlink(repo, link, target)
                result = self.run_script()
                self.assert_checked_out_not_opened(result, "links Claude config through a symlink")
                self.assertIn(link, result.stderr)

    def test_unrelated_symlink_is_fine(self):
        """A symlink with an ordinary name does not block the review."""
        repo = self.make_clone("Client/Repo")
        self.commit_symlink(repo, "docs-link", "file.txt")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_shell_in_url_and_title_is_not_executed(self):
        """Shell syntax in a PR's URL or title is passed as text, never run."""
        self.make_clone("Client/Repo")
        url = f"{URL}$(touch pwned);touch pwned2"
        self.set_prs(f"Owner/Repo\t7\t$(touch pwned3)\tsomeone\t{url}")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        command = self.calls("tmux")[2][3]
        self.assertEqual(claude_argv(command, self.tmp), ["1", f"Review pull request {url}"])
        self.assertEqual(list(self.tmp.glob("pwned*")), [])


if __name__ == "__main__":
    unittest.main()
