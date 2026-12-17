#!/usr/bin/env python3
"""Tests for bin/org-templates-check.

gh is a stub on PATH that serves files from a temporary upstream tree, so the suite needs no
network and never names a real repository.
"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "bin" / "org-templates-check"
TEMPLATES = ROOT / "git" / "templates"

GH = """#!/bin/bash
for arg in "$@"; do printf '%s\\n' "$arg"; done >>"$STUB_LOG"
path="${@: -1}"
path="${path#repos/*/*/contents/}"
[ -f "$UPSTREAM/$path" ] || { echo "HTTP 404: Not Found" >&2; exit 1; }
cat "$UPSTREAM/$path"
"""


class OrgTemplatesCheck(unittest.TestCase):
    """An upstream tree starting identical to the copies, changed per test."""

    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.upstream, stubs, self.log = tmp / "upstream", tmp / "stubs", tmp / "gh.log"
        shutil.copytree(TEMPLATES / "org", self.upstream)
        target = self.upstream / ".github" / "pull_request_template.md"
        shutil.copyfile(TEMPLATES / "pull-request.md", target)
        stubs.mkdir()
        (stubs / "gh").write_text(GH, encoding="utf-8")
        (stubs / "gh").chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{stubs}:{os.environ['PATH']}",
            "UPSTREAM": str(self.upstream),
            "STUB_LOG": str(self.log),
            "ORG_TEMPLATES_REPO": "example/.github",
        }

    def run_check(self, **overrides):
        """Run the check with the stub env plus overrides, where None unsets a key."""
        env = {k: v for k, v in {**self.env, **overrides}.items() if v is not None}
        return subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, check=False)

    def test_identical_copies_pass(self):
        """Matching copies exit 0 and print no diff."""
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")

    def test_every_copy_is_compared(self):
        """Each file under org/, plus the PR template, is fetched at its mirrored path."""
        self.run_check()
        fetched = {
            line.split("/contents/", 1)[1]
            for line in self.log.read_text(encoding="utf-8").splitlines()
            if "/contents/" in line
        }
        expected = {
            p.relative_to(TEMPLATES / "org").as_posix()
            for p in (TEMPLATES / "org").rglob("*")
            if p.is_file()
        }
        self.assertEqual(fetched, expected | {".github/pull_request_template.md"})

    def test_requests_the_named_repository_raw(self):
        """The fetch targets ORG_TEMPLATES_REPO and asks for raw content."""
        self.run_check()
        log = self.log.read_text(encoding="utf-8")
        self.assertIn("Accept: application/vnd.github.raw", log)
        self.assertIn("repos/example/.github/contents/.github/SECURITY.md", log)

    def test_unset_repository_skips_without_fetching(self):
        """No repository configured means a visible skip and no gh call."""
        result = self.run_check(ORG_TEMPLATES_REPO=None)
        self.assertEqual(result.returncode, 0)
        self.assertIn("skipped", result.stderr)
        self.assertFalse(self.log.exists())

    def test_changed_upstream_reports_drift(self):
        """A changed upstream file exits 1 with a labelled diff."""
        target = self.upstream / ".github" / "SUPPORT.md"
        target.write_text(target.read_text(encoding="utf-8") + "extra\n", encoding="utf-8")
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("upstream .github/SUPPORT.md", result.stdout)
        self.assertIn("-extra", result.stdout)

    def test_trailing_newline_difference_is_drift(self):
        """A difference only in the final newline is still drift."""
        target = self.upstream / "workflow-templates" / "node-ci.yml"
        target.write_text(target.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
        self.assertEqual(self.run_check().returncode, 1)

    def test_missing_upstream_file_is_an_error_not_a_pass(self):
        """An unfetchable file exits 2 instead of passing silently."""
        (self.upstream / ".github" / "CONTRIBUTING.md").unlink()
        result = self.run_check()
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot fetch .github/CONTRIBUTING.md", result.stderr)

    def test_fetch_error_outranks_drift(self):
        """Exit 2 wins when a fetch fails and another file drifted."""
        (self.upstream / ".github" / "CONTRIBUTING.md").unlink()
        (self.upstream / ".github" / "SUPPORT.md").write_text("changed\n", encoding="utf-8")
        self.assertEqual(self.run_check().returncode, 2)


if __name__ == "__main__":
    unittest.main()
