#!/usr/bin/env python3
"""Tests for the require-db-copy-approval PreToolUse hook.

Run: python3 claude/hooks/tests/test_require_db_copy_approval.py
Uses stdlib unittest only, no third-party dependencies, identical on macOS and Linux.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from _harness import (
    NON_PROMPTING_MODES,
    PROMPTING_MODES,
    bash_decision,
    load_hook,
    run_standalone,
)

HOOK = "require-db-copy-approval.py"
hook = load_hook(HOOK)


def run_hook(command, mode="default", tool="Bash", cwd=None):
    """Ask the gate what it would decide about `command`.

    :param command: the shell command the model would run
    :param mode: permission mode reported by the session
    :param tool: tool name to report
    :param cwd: working directory to report
    :return: the hookSpecificOutput dict, or None when the hook stayed silent
    """
    return bash_decision(hook, command, mode, tool, cwd)


def gated(command):
    """Report whether a command would be put to the user.

    :param command: the shell command the model would run
    :return: True when the hook returns a decision
    """
    return run_hook(command) is not None


class TestCopiesAreGated(unittest.TestCase):
    """Every way a backup or restore reaches SQL Server from the shell is gated."""

    def test_backup_in_a_query_flag(self):
        """A backup passed with -Q is gated."""
        self.assertTrue(
            gated("sqlcmd -S localhost -Q \"BACKUP DATABASE AppDb TO DISK='/tmp/a.bak'\"")
        )

    def test_restore_as_a_new_database(self):
        """Restoring a backup under a new name is how a per-PR copy is made."""
        self.assertTrue(
            gated(
                "docker exec db sqlcmd -Q \"RESTORE DATABASE AppDb_pr1 FROM DISK='/b/a.bak' "
                "WITH MOVE 'AppDb' TO '/d/AppDb_pr1.mdf'\""
            )
        )

    def test_statement_in_a_heredoc_fed_to_sqlcmd(self):
        """A heredoc body fed to sqlcmd is executed, so it is scanned."""
        self.assertTrue(
            gated("sqlcmd -S localhost <<'SQL'\nBACKUP DATABASE AppDb TO DISK='x'\nSQL")
        )

    def test_statement_echoed_into_sqlcmd(self):
        """Printed text piped into sqlcmd is executed, so it is scanned."""
        self.assertTrue(gated("echo \"RESTORE DATABASE AppDb FROM DISK='x'\" | sqlcmd"))

    def test_lower_case_and_spread_out(self):
        """T-SQL keywords are case-insensitive and take any whitespace between them."""
        self.assertTrue(gated("sqlcmd -Q \"backup\n   database AppDb to disk='x'\""))

    def test_log_backup_and_restore(self):
        """Log backups and restores are the same waste and are gated too."""
        self.assertTrue(gated("sqlcmd -Q \"BACKUP LOG AppDb TO DISK='x'\""))
        self.assertTrue(gated("sqlcmd -Q \"RESTORE LOG AppDb FROM DISK='x'\""))

    def test_new_and_cloned_databases(self):
        """An empty or schema-only database is still a new database."""
        self.assertTrue(gated('sqlcmd -Q "CREATE DATABASE AppDb_test"'))
        self.assertTrue(gated('psql -c "create database app_test"'))
        self.assertTrue(gated('sqlcmd -Q "DBCC CLONEDATABASE (AppDb, AppDb_clone)"'))

    def test_copied_database_files(self):
        """Copying the files is a copy of the database, whichever side of Docker they are on."""
        for command in (
            "cp data/AppDb.mdf data/AppDb2.mdf",
            "docker cp db:/var/opt/mssql/data/AppDb.MDF .",
            "docker exec db cp /d/AppDb.bak /d/b.bak",
        ):
            with self.subTest(command=command):
                self.assertTrue(gated(command))


class TestFilesTheCommandRuns(unittest.TestCase):
    """A statement kept in a file is found when a command runs that file."""

    def setUp(self):
        """Create files that make a database and files that do not."""
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.write("copy.sql", "RESTORE DATABASE AppDb2 FROM DISK='x'")
        self.write("query.sql", "SELECT 1")
        self.write("copy.sh", '#!/bin/sh\nsqlcmd -Q "CREATE DATABASE AppDb2"\n')
        self.write("query.sh", '#!/bin/sh\nsqlcmd -Q "SELECT 1"\n')

    def write(self, name, content, encoding="utf-8"):
        """Write a file in the test's directory.

        :param name: file name
        :param content: file body
        :param encoding: text encoding
        """
        (self.dir / name).write_text(content, encoding=encoding)

    def assert_gated(self, expected, *commands):
        """Check whether each command is gated when run from the test's directory.

        :param expected: True when the commands must be gated
        :param commands: shell commands
        """
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(run_hook(command, cwd=str(self.dir)) is not None, expected)

    def test_sql_file_forms(self):
        """Every way a SQL file reaches a client is read."""
        self.assert_gated(
            True,
            "sqlcmd -S localhost -i copy.sql",
            "sqlcmd -icopy.sql",
            "sqlcmd -i query.sql,copy.sql",
            f"sqlcmd -i {self.dir}/copy.sql",
            "/opt/mssql-tools18/bin/sqlcmd --input-file=copy.sql",
            "docker exec -i db /opt/mssql-tools18/bin/sqlcmd < copy.sql",
            "cat copy.sql | docker exec -i db sqlcmd",
            "bash -c 'sqlcmd -i copy.sql'",
            "psql -f copy.sql",
        )

    def test_harmless_sql_files(self):
        """The same forms pass when the file creates nothing."""
        self.assert_gated(
            False,
            "sqlcmd -i query.sql",
            "docker exec -i db sqlcmd < query.sql",
            "cat query.sql | sqlcmd",
        )

    def test_unreadable_sql_file(self):
        """A file inside a container or behind a variable is put to the user."""
        self.assert_gated(
            True,
            "docker exec db sqlcmd -i /scripts/unknown.sql",
            'for f in *.sql; do sqlcmd -i "$f"; done',
        )

    def test_sql_file_too_large_to_scan(self):
        """A file too large to scan in time is asked about, not waved through."""
        with (self.dir / "large.sql").open("wb") as large:
            large.truncate(hook.SCAN_LIMIT_BYTES + 1)
        self.assert_gated(True, "sqlcmd -i large.sql")

    def test_utf16_sql_file(self):
        """SSMS saves UTF-16, which must not hide the statement."""
        self.write("wide.sql", "CREATE DATABASE AppDb2", encoding="utf-16")
        self.assert_gated(True, "sqlcmd -i wide.sql")

    def test_file_written_by_the_same_command(self):
        """The heredoc body decides, since the file does not exist yet."""
        self.assert_gated(True, "cat > n.sql <<'E'\nCREATE DATABASE X\nE\nsqlcmd -i n.sql")
        self.assert_gated(False, "cat > n.sql <<'E'\nSELECT 1\nE\nsqlcmd -i n.sql")

    def test_scripts(self):
        """A script is read whether it is run by an interpreter or directly."""
        self.assert_gated(
            True, "bash copy.sh", "sh -x copy.sh", "./copy.sh", "source copy.sh", "bash < copy.sh"
        )
        self.assert_gated(False, "bash query.sh", "./query.sh", "python3 -m pytest", "bash gone.sh")

    def test_reading_a_file_runs_nothing(self):
        """Looking at a file that holds the statement is not running it."""
        self.assert_gated(
            False, "cat copy.sql", "git diff copy.sql", "vim copy.sh", "grep sqlcmd -i copy.sql"
        )

    def test_prompt_names_the_file(self):
        """The user sees which file holds the statement."""
        reason = run_hook("sqlcmd -i copy.sql", cwd=str(self.dir))["permissionDecisionReason"]
        self.assertIn("RESTORE DATABASE (in copy.sql)", reason)


class TestOtherCommandsPassThrough(unittest.TestCase):
    """What creates or copies no database is left alone."""

    def test_read_only_restore_variants(self):
        """Inspecting a backup file creates nothing."""
        for verb in ("FILELISTONLY", "HEADERONLY", "VERIFYONLY"):
            with self.subTest(verb=verb):
                self.assertFalse(gated(f"sqlcmd -Q \"RESTORE {verb} FROM DISK='x'\""))

    def test_ordinary_queries(self):
        """Queries against the database under test are what the rule asks for."""
        self.assertFalse(gated('sqlcmd -Q "SELECT name FROM sys.databases"'))
        self.assertFalse(gated('sqlcmd -Q "EXEC dbo.usp_Example"'))

    def test_statements_that_only_share_a_prefix(self):
        """These act inside an existing database."""
        for kind in ("AUDIT SPECIFICATION x", "ENCRYPTION KEY", "SCOPED CREDENTIAL x"):
            with self.subTest(kind=kind):
                self.assertFalse(gated(f'sqlcmd -Q "CREATE DATABASE {kind}"'))

    def test_other_copies(self):
        """Copying ordinary files, or to a .bak name, copies no database."""
        self.assertFalse(gated("cp a.json b.json"))
        self.assertFalse(gated("cp settings.json settings.json.bak"))

    def test_keyword_inside_an_identifier(self):
        """A word that merely ends in BACKUP is not the statement."""
        self.assertFalse(gated('sqlcmd -Q "SELECT * FROM NIGHTLYBACKUP DATABASES"'))

    def test_other_tools_are_ignored(self):
        """The gate only reads Bash calls."""
        self.assertIsNone(run_hook("BACKUP DATABASE AppDb TO DISK='x'", tool="Write"))


class TestModeHandling(unittest.TestCase):
    """The decision follows the shared approval contract: ask where possible, never allow."""

    command = "sqlcmd -Q \"BACKUP DATABASE AppDb TO DISK='x'\""

    def test_prompting_modes_ask(self):
        """Every mode that renders a dialog gets one."""
        for mode in PROMPTING_MODES:
            with self.subTest(mode=mode):
                self.assertEqual(run_hook(self.command, mode)["permissionDecision"], "ask")

    def test_non_prompting_modes_deny(self):
        """A mode that cannot prompt is denied rather than allowed."""
        for mode in NON_PROMPTING_MODES:
            with self.subTest(mode=mode):
                self.assertEqual(run_hook(self.command, mode)["permissionDecision"], "deny")

    def test_reason_names_this_rule(self):
        """The prompt cites the local-database rule, not the CLAUDE.md working preferences."""
        reason = run_hook(self.command)["permissionDecisionReason"]
        self.assertIn("tested in place", reason)
        self.assertNotIn("Working Preferences", reason)

    def test_summary_lists_each_statement_once(self):
        """A command repeating a statement names it once."""
        reason = run_hook(
            "sqlcmd -Q \"BACKUP DATABASE A TO DISK='a'; backup database B TO DISK='b'; "
            "RESTORE DATABASE C FROM DISK='a'\""
        )["permissionDecisionReason"]
        self.assertIn("runs BACKUP DATABASE, RESTORE DATABASE.", reason)


class TestMalformedInput(unittest.TestCase):
    """A payload the hook cannot read never takes the tool call down."""

    def test_non_json_stdin(self):
        """Garbage on stdin exits cleanly and decides nothing."""
        result = run_standalone(HOOK, stdin="not json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_missing_command(self):
        """A Bash payload without a command decides nothing."""
        self.assertIsNone(run_hook(""))


if __name__ == "__main__":
    unittest.main()
