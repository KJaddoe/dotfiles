#!/usr/bin/env python3
"""Tests for bin/zsh-history-prune.

The script rewrites the shell history in place, so a regression silently destroys history that
has no backup. Every test works on a throwaway file; zsh itself is real, and the suite skips when
zsh is not installed.
"""

import fcntl
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "zsh-history-prune"
ZSH = shutil.which("zsh")
DAY = 86400


def entry(age_days, command):
    """Return one EXTENDED_HISTORY line for a command run age_days ago."""
    return f": {int(time.time() - age_days * DAY)}:0;{command}\n"


@unittest.skipUnless(ZSH, "zsh is not installed")
class PruneTestCase(unittest.TestCase):
    """Base case providing a throwaway history file."""

    def setUp(self):
        """Create a temp dir holding the history file path."""
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.hist = self.tmp / "history"

    def write(self, *lines):
        """Write the history file from text lines."""
        self.hist.write_text("".join(lines), encoding="utf-8")

    def run_script(self, *args):
        """Run the prune on the history file, with extra args before the path."""
        return subprocess.run(
            [str(SCRIPT), *args, str(self.hist)], capture_output=True, text=True, check=False
        )


class PruneTest(PruneTestCase):
    """Old entries go, recent ones stay, byte for byte."""

    def test_drops_old_keeps_recent(self):
        """Only the entry past the cutoff disappears."""
        recent, now = entry(10, "recent"), entry(0, "now")
        self.write(entry(100, "old"), recent, now)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.hist.read_text(encoding="utf-8"), recent + now)

    def test_multiline_entry_moves_as_one(self):
        """Continuation lines follow their entry, whether it is dropped or kept."""
        old = f": {int(time.time() - 100 * DAY)}:0;for x in a; do\\\n  echo $x\\\ndone\n"
        new = f": {int(time.time() - DAY)}:0;cat <<EOF\\\n: 1:0;not an entry\\\nEOF\n"
        self.write(old, new)
        self.run_script()
        self.assertEqual(self.hist.read_text(encoding="utf-8"), new)

    def test_days_option(self):
        """-d moves the cutoff."""
        recent = entry(20, "b")
        self.write(entry(40, "a"), recent)
        self.run_script("-d", "30")
        self.assertEqual(self.hist.read_text(encoding="utf-8"), recent)

    def test_rewrites_in_place(self):
        """The inode survives, so a shell holding the file open keeps writing to the real one."""
        self.write(entry(100, "old"), entry(1, "new"))
        inode = self.hist.stat().st_ino
        self.run_script()
        self.assertEqual(self.hist.stat().st_ino, inode)

    def test_non_ascii_bytes_round_trip(self):
        """zsh's metafied bytes and UTF-8 come back unchanged."""
        keep = entry(1, "echo café").encode() + b": 1999999999:0;echo \x83\xa0x\n"
        self.hist.write_bytes(entry(100, "old").encode() + keep)
        self.run_script()
        self.assertEqual(self.hist.read_bytes(), keep)

    def test_result_is_readable_by_zsh(self):
        """zsh loads the rewritten file with the expected entries."""
        self.write(entry(100, "old"), entry(2, "echo one"), entry(1, "echo two"))
        self.run_script()
        out = subprocess.run(
            [ZSH, "-fc", 'setopt extendedhistory; fc -R "$1"; fc -ln 1', "_", str(self.hist)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        self.assertEqual(out.split("\n")[:2], ["echo one", "echo two"])


class EdgeCaseTest(PruneTestCase):
    """Nothing to prune means nothing is written."""

    def test_nothing_old_leaves_file_untouched(self):
        """A file with only recent entries keeps its mtime."""
        self.write(entry(1, "a"))
        os.utime(self.hist, (1, 1))
        self.run_script()
        self.assertEqual(self.hist.stat().st_mtime, 1)

    def test_untimestamped_lead_lines_are_kept(self):
        """Lines from before EXTENDED_HISTORY have no age, so they stay."""
        recent = entry(1, "new")
        self.write("ls\n", "pwd\n", entry(100, "old"), recent)
        self.run_script()
        self.assertEqual(self.hist.read_text(encoding="utf-8"), "ls\npwd\n" + recent)

    def test_everything_old_empties_the_file(self):
        """When every entry is past the cutoff the file ends up empty, not holding a blank line."""
        self.write(entry(100, "a"), entry(200, "b"))
        self.run_script()
        self.assertEqual(self.hist.read_bytes(), b"")

    def test_missing_file_is_not_created(self):
        """No history file yet is a no-op."""
        result = self.run_script()
        self.assertEqual(result.returncode, 0)
        self.assertFalse(self.hist.exists())

    def test_help(self):
        """--help prints usage and exits 0."""
        result = subprocess.run(
            [str(SCRIPT), "--help"], capture_output=True, text=True, check=False
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage: zsh-history-prune", result.stdout)


class RejectionTest(PruneTestCase):
    """What must not work leaves the file exactly as it was."""

    def assert_untouched(self, result, status):
        """Assert the exit status and that the history file is unchanged."""
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertEqual(self.hist.read_text(encoding="utf-8"), self.original)

    def setUp(self):
        """Seed a file that a successful run would change."""
        super().setUp()
        self.original = entry(100, "old") + entry(1, "new")
        self.write(self.original)

    def test_locked_file_is_skipped(self):
        """While another process holds the fcntl lock, the prune gives up without writing."""
        with open(self.hist, "r+b") as handle:
            fcntl.lockf(handle, fcntl.LOCK_EX)
            result = self.run_script()
        self.assert_untouched(result, 1)
        self.assertIn("locked", result.stderr)

    def test_bad_days(self):
        """-d accepts only a positive whole number."""
        for value in ("0", "-5", "abc", "1.5", "$(touch pwned)"):
            with self.subTest(value=value):
                self.assert_untouched(self.run_script("-d", value), 2)
        self.assertEqual(list(self.tmp.glob("pwned*")), [])

    def test_unknown_option(self):
        """An unknown option exits 2."""
        self.assert_untouched(self.run_script("--bogus"), 2)

    def test_shell_in_entries_is_not_executed(self):
        """History text is data: command substitutions in it never run."""
        self.write(entry(100, "$(touch pwned1)"), entry(1, "`touch pwned2`"))
        result = subprocess.run(
            [str(SCRIPT), str(self.hist)], cwd=self.tmp, capture_output=True, check=False
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(list(self.tmp.glob("pwned*")), [])

    def test_path_with_shell_characters(self):
        """A history path with spaces and metacharacters is used literally."""
        self.hist = self.tmp / "my hist;$(touch pwned)"
        recent = entry(1, "new")
        self.write(entry(100, "old"), recent)
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.hist.read_text(encoding="utf-8"), recent)
        self.assertEqual(list(self.tmp.glob("pwned")), [])


if __name__ == "__main__":
    unittest.main()
