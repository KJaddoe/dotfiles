#!/usr/bin/env python3
"""PreToolUse(Bash) gate: creating, backing up, restoring or copying a database needs approval.

Local databases are tested in place: no new database, no backup, no copy. See docs/configuration.md.
"""

import re
import sys
from pathlib import Path

from _hookutil import (
    approval_decision,
    clip_summary,
    command_directory,
    command_segments,
    emit_decision,
    flag_values,
    heredoc_bodies,
    read_bash_payload,
    redirect_targets,
    strip_heredocs,
)

RULE = "local databases are tested in place, never created, backed up or copied for a test"

# Heredoc bodies and printed text are scanned too: `sqlcmd <<SQL` and `echo ... | sqlcmd` run them.
STATEMENTS = re.compile(
    r"\b(?:(?:BACKUP|RESTORE)\s+(?:DATABASE|LOG)"
    r"|CREATE\s+DATABASE(?!\s+(?:AUDIT|ENCRYPTION|SCOPED)\b)"
    r"|DBCC\s+CLONEDATABASE)\b",
    re.IGNORECASE,
)

DATABASE_FILE = re.compile(r"\.(?:mdf|ndf|ldf|bak)$", re.IGNORECASE)

# Each client's flags that name a SQL file to run.
SQL_CLIENTS = {"sqlcmd": ("-i", "--input-file"), "psql": ("-f", "--file")}

INTERPRETERS = {"bash", "sh", "zsh", "python", "python3", "pwsh", "source", "."}

# First words that can stand in front of the program that actually runs.
RUNNERS = {
    "!",
    "do",
    "docker",
    "docker-compose",
    "else",
    "if",
    "kubectl",
    "podman",
    "then",
    "timeout",
}

# Scanning more than this risks the hook's own timeout, which would let the command through.
SCAN_LIMIT_BYTES = 20_000_000


def copy_statements(text):
    """List the statements that create or copy a database, in order, without repeats.

    :param text: a shell command, or the content of a file it runs
    :return: the statements, normalised to upper case with single spaces
    """
    found = [" ".join(match.group(0).upper().split()) for match in STATEMENTS.finditer(text)]
    return list(dict.fromkeys(found))


def program_arguments(tokens, names):
    """Find a program one command runs, directly or behind a runner such as `docker exec`.

    :param tokens: one command's tokens
    :param names: program names to look for
    :return: (name, arguments) pair, or (None, []) when none of them runs
    """
    reach = len(tokens) if tokens[0] in RUNNERS else 1
    for index, token in enumerate(tokens[:reach]):
        name = Path(token).name or token
        if name in names:
            return name, tokens[index + 1 :]
    return None, []


def stdin_files(arguments):
    """List the files redirected into a program.

    :param arguments: the program's tokens
    :return: list of paths
    """
    return [after for token, after in zip(arguments, arguments[1:]) if token == "<"]


def sql_files(segments):
    """List the SQL files a command feeds to a database client.

    :param segments: the command's token lists
    :return: list of paths, as the command spells them
    """
    paths, piped, has_client = [], [], False
    for tokens in segments:
        if tokens[0] == "cat":
            piped.extend(token for token in tokens[1:] if token.lower().endswith(".sql"))
        client, arguments = program_arguments(tokens, SQL_CLIENTS)
        if not client:
            continue
        has_client = True
        flags = SQL_CLIENTS[client]
        named = flag_values(arguments, flags)
        named += [token[2:] for token in arguments if re.match(rf"{flags[0]}[^=]", token)]
        paths.extend(path for value in named for path in value.split(",") if path)
        paths.extend(stdin_files(arguments))
    return paths + (piped if has_client else [])


def script_files(segments):
    """List the shell, Python and PowerShell scripts a command runs.

    :param segments: the command's token lists
    :return: list of paths, as the command spells them
    """
    paths = []
    for tokens in segments:
        interpreter, arguments = program_arguments(tokens, INTERPRETERS)
        if interpreter:
            paths.extend([token for token in arguments if not token.startswith("-")][:1])
            paths.extend(stdin_files(arguments))
        elif "/" in tokens[0]:
            paths.append(tokens[0])
    return paths


def nested_segments(segments):
    """Add the commands passed as text to a shell's `-c`, one level deep.

    :param segments: the command's token lists
    :return: the same lists followed by those of each nested command
    """
    nested = []
    for tokens in segments:
        _, arguments = program_arguments(tokens, INTERPRETERS)
        for text in flag_values(arguments, ("-c", "-lc")):
            nested.extend(command_segments(text))
    return segments + nested


def file_text(path, base):
    """Read a file a command would run.

    :param path: path as the command spells it
    :param base: directory the command acts in
    :return: the content, or None when it cannot be read or is too large to scan
    """
    try:
        target = base / Path(path).expanduser()
        if not target.is_file() or target.stat().st_size > SCAN_LIMIT_BYTES:
            return None
        # Dropping NULs lets the UTF-16 files SSMS saves match the same pattern as UTF-8.
        return target.read_bytes().replace(b"\0", b"").decode("utf-8", errors="ignore")
    except (OSError, RuntimeError, ValueError):
        return None


def copy_actions(cmd, cwd):
    """List everything in a command that creates or copies a database, or that may hide it.

    :param cmd: full shell command
    :param cwd: the session's working directory
    :return: list of labels, without repeats
    """
    shell = strip_heredocs(cmd)
    base = command_directory(shell, cwd)
    segments = nested_segments(command_segments(shell))
    actions = copy_statements(cmd)

    # A file this command writes from a heredoc does not exist yet, but its body is in `cmd`.
    written = redirect_targets(cmd) if heredoc_bodies(cmd) else []
    for path in sql_files(segments):
        text = file_text(path, base)
        if text is None and path not in written:
            actions.append(f"a SQL file this gate could not read ({path})")
        actions.extend(f"{found} (in {path})" for found in copy_statements(text or ""))

    for path in script_files(segments):
        text = file_text(path, base) or ""
        actions.extend(f"{found} (in {path})" for found in copy_statements(text))

    for tokens in segments:
        _, arguments = program_arguments(tokens, {"cp"})
        actions.extend(
            f"a copy of a database file ({path})"
            for path in arguments[:-1]
            if DATABASE_FILE.search(path)
        )
    return list(dict.fromkeys(actions))


def copy_summary(actions, cmd):
    """Summarise what the command would do, for the approval prompt.

    :param actions: what was detected
    :param cmd: full shell command, as the user would see it run
    :return: human-readable summary
    """
    return clip_summary(
        f"This command runs {', '.join(actions)}.\n\n"
        f"Full:   {cmd.strip()}\n\n"
        "Test in the existing database, in a transaction that is rolled back."
    )


def main():
    """Turn a command that creates or copies a database into an approval decision."""
    data, cmd = read_bash_payload()
    if data is None:
        sys.exit(0)

    actions = copy_actions(cmd, data.get("cwd") or ".")
    if not actions:
        sys.exit(0)

    mode = data.get("permission_mode") or "default"
    emit_decision(
        *approval_decision(mode, "new database or copy", copy_summary(actions, cmd), RULE)
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
