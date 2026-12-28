#!/usr/bin/env python3
"""Tests for bin/tmux-menu.

tmux is a stub on PATH that serves canned list-keys output and logs display-menu, so the suite
needs no tmux server and never opens a menu in your session.
"""

import os
import unittest
from pathlib import Path

from stubs import run, sandbox, tmux_calls

SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "tmux-menu"

TMUX = """#!/bin/bash
case "$1" in
list-keys)
    if [ "$2" = -N ]; then cat "$STUB_LOG/notes"; else cat "$STUB_LOG/keys"; fi
    ;;
display-message) echo "%5 ${STUB_HEIGHT:-50}" ;;
show-options) echo C-b ;;
display-menu)
    for arg in "$@"; do printf '%s\\0' "$arg"; done >>"$STUB_LOG/tmux"
    printf '\\n' >>"$STUB_LOG/tmux"
    ;;
esac
exit 0
"""

KEYS = r"""bind-key    -T prefix c       new-window
bind-key    -T prefix z       resize-pane -Z
bind-key    -T prefix \"      split-window -v -c "#{pane_current_path}"
bind-key    -T prefix \;      last-pane
bind-key -r -T prefix H       resize-pane -L 5
bind-key    -T prefix d       detach-client
bind-key    -T prefix [       copy-mode
bind-key    -T prefix P       display-popup -EE open-project
bind-key    -T prefix &       confirm-before -p "kill-window #W? (y/n)" kill-window
bind-key    -T prefix M-Right select-pane -R
"""

NOTES = """c       Create a new window
z       Zoom the active pane
;       Move to the previously active pane
d       Detach the current client
"""


class MenuTestCase(unittest.TestCase):
    """Base case providing the tmux stub, canned bindings and a default environment."""

    def setUp(self):
        """Create the stub dir and the log dir holding the canned list-keys output."""
        _, self.log, stubs = sandbox(self, {"tmux": TMUX})
        self.set_keys(KEYS, NOTES)
        self.env = {
            **os.environ,
            "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
            "STUB_LOG": str(self.log),
        }

    def set_keys(self, keys, notes):
        """Replace the canned list-keys and list-keys -N output."""
        (self.log / "keys").write_text(keys, encoding="utf-8")
        (self.log / "notes").write_text(notes, encoding="utf-8")

    def run_script(self, *args, **env):
        """Run tmux-menu with the default environment plus overrides."""
        return run(SCRIPT, *args, env=self.env, **env)

    def menu(self, *args, **env):
        """Run tmux-menu on a client and return the display-menu items as (label, key, command)."""
        result = self.run_script("-c", "/dev/ttys001", *args, **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = tmux_calls(self.log)
        self.assertEqual(len(calls), 1)
        argv = calls[0]
        self.assertEqual(argv[:5], ["display-menu", "-c", "/dev/ttys001", "-t", "%5"])
        items = argv[11:]
        return [tuple(items[i : i + 3]) for i in range(0, len(items), 3)]


class TopLevelTest(MenuTestCase):
    """Without a group the menu lists the groups that have keys."""

    def test_lists_groups_with_counts(self):
        """Each non-empty group appears once, in the fixed order, opening its own menu."""
        self.assertEqual(
            self.menu(),
            [
                ("windows (2)", "w", 'run-shell "tmux-menu -c /dev/ttys001 w"'),
                ("panes (5)", "a", 'run-shell "tmux-menu -c /dev/ttys001 a"'),
                ("sessions (1)", "s", 'run-shell "tmux-menu -c /dev/ttys001 s"'),
                ("copy (1)", "y", 'run-shell "tmux-menu -c /dev/ttys001 y"'),
                ("other (1)", "o", 'run-shell "tmux-menu -c /dev/ttys001 o"'),
            ],
        )

    def test_every_binding_lands_in_exactly_one_group(self):
        """The group counts add up to every binding, so none is left out."""
        total = sum(int(label.split("(")[1].rstrip(")")) for label, _, _ in self.menu())
        self.assertEqual(total, len(KEYS.splitlines()))

    def test_no_bindings_fails(self):
        """An empty key table is an error, not an empty menu."""
        self.set_keys("", "")
        result = self.run_script("-c", "/dev/ttys001")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no prefix bindings", result.stderr)


class GroupTest(MenuTestCase):
    """A group menu shows each key with its full keystroke."""

    def test_label_leads_with_keystroke_and_note(self):
        """The prefix and key come first, then the note."""
        self.assertIn(
            ("C-b c        Create a new window", "c", "new-window"),
            self.menu("w"),
        )

    def test_unnoted_binding_falls_back_to_command(self):
        """Without a note the command text is the label."""
        labels = [label for label, _, _ in self.menu("o")]
        self.assertEqual(labels, ["C-b P        display-popup -EE open-project"])

    def test_padded_notes_do_not_repeat_the_key(self):
        """Newer tmux pads each note line with a leading space, which must not reach the label."""
        self.set_keys(KEYS, "".join(f" {line}\n" for line in NOTES.splitlines()))
        labels = [label for label, _, _ in self.menu("w")]
        self.assertIn("C-b c        Create a new window", labels)

    def test_hash_is_doubled_in_label_and_command(self):
        """tmux format-expands both, so a literal # must reach it as ##."""
        item = [i for i in self.menu("a") if i[1] == '"'][0]
        self.assertIn('"##{pane_current_path}"', item[0])
        self.assertEqual(item[2], 'split-window -v -c "##{pane_current_path}"')

    def test_escaped_keys_are_unescaped(self):
        """list-keys prints some keys with a backslash; the menu key must be the bare key."""
        keys = [key for _, key, _ in self.menu("a")]
        self.assertIn('"', keys)
        self.assertNotIn('\\"', keys)

    def test_semicolon_key_stays_escaped(self):
        """A bare ; argument is tmux's command separator, so it is passed as \\;."""
        keys = [key for _, key, _ in self.menu("a")]
        self.assertIn("\\;", keys)
        self.assertNotIn(";", keys)

    def test_repeat_binding_reopens_its_group(self):
        """A -r binding runs, then shows the same page again so it can be pressed again."""
        item = [i for i in self.menu("a") if i[1] == "H"][0]
        self.assertEqual(item[2], 'resize-pane -L 5 ; run-shell "tmux-menu -c /dev/ttys001 a 1"')

    def test_up_and_down_stay_free_for_navigation(self):
        """An item's own key beats menu navigation, so Up and Down are listed without one."""
        keys = "".join(
            f"bind-key -r -T prefix {key}       select-pane -{key[0]}\n"
            for key in ("Up", "Down", "Left")
        )
        self.set_keys(keys, "")
        reopen = ' ; run-shell "tmux-menu -c /dev/ttys001 a 1"'
        self.assertEqual(
            self.menu("a"),
            [
                ("C-b Up    select-pane -U", "", "select-pane -U" + reopen),
                ("C-b Down  select-pane -D", "", "select-pane -D" + reopen),
                ("C-b Left  select-pane -L", "Left", "select-pane -L" + reopen),
            ],
        )

    def test_kill_through_confirm_groups_by_target(self):
        """confirm-before ... kill-window counts as a window key, not as other."""
        self.assertIn("&", [key for _, key, _ in self.menu("w")])


class PagingTest(MenuTestCase):
    """A group taller than the client is split into pages."""

    def setUp(self):
        """Give the panes group more keys than a short client can show."""
        super().setUp()
        keys = "".join(f"bind-key    -T prefix {n}       select-pane -t {n}\n" for n in range(9))
        self.set_keys(keys, "")

    def test_pages_cover_every_key_once(self):
        """Each page links to the next and together they hold every key."""
        seen = []
        page = 1
        while True:
            (self.log / "tmux").unlink(missing_ok=True)
            items = self.menu("a", str(page), STUB_HEIGHT="9")
            more = items.pop() if items[-1][0] == "more..." else None
            seen += [key for _, key, _ in items]
            if more is None:
                break
            page += 1
            self.assertEqual(more[1:], ("Tab", f'run-shell "tmux-menu -c /dev/ttys001 a {page}"'))
        self.assertEqual(seen, [str(n) for n in range(9)])
        self.assertEqual(page, 3)

    def test_tab_binding_leaves_tab_to_paging(self):
        """A bound Tab is listed without its key, so Tab always reaches the next page."""
        keys = "bind-key    -T prefix Tab       switch-client -T panes\n"
        self.set_keys(keys + "bind-key    -T prefix z       detach-client\n" * 9, "")
        items = self.menu("s", STUB_HEIGHT="9")
        self.assertEqual(
            items[0], ("C-b Tab  switch-client -T panes", "", "switch-client -T panes")
        )
        self.assertEqual([label for label, key, _ in items if key == "Tab"], ["more..."])

    def test_page_past_the_end_fails(self):
        """Asking for a page that does not exist is an error."""
        result = self.run_script("-c", "/dev/ttys001", "a", "9", STUB_HEIGHT="9")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no page 9", result.stderr)


class RejectTest(MenuTestCase):
    """Bad input is refused before anything reaches tmux."""

    def assert_refused(self, *args, code=1):
        """Run with args and assert the given exit code and no display-menu call."""
        result = self.run_script(*args)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertEqual(tmux_calls(self.log), [])
        return result

    def test_client_is_required(self):
        """Without -c there is no client to show the menu on."""
        self.assert_refused(code=2)

    def test_client_name_injection_is_refused(self):
        """The client name is spliced into a shell command, so quotes and ; are rejected."""
        self.assert_refused("-c", '/dev/tty"; touch /tmp/x; "')

    def test_unknown_group_is_refused(self):
        """Only the five groups exist."""
        self.assertIn("unknown group", self.assert_refused("-c", "/dev/ttys001", "q").stderr)

    def test_non_numeric_page_is_refused(self):
        """The page is spliced into a command too, so it must be a positive number."""
        self.assert_refused("-c", "/dev/ttys001", "a", "1;x")
        self.assert_refused("-c", "/dev/ttys001", "a", "0")

    def test_unknown_option(self):
        """An unknown flag prints usage and exits 2."""
        self.assert_refused("-x", code=2)

    def test_help(self):
        """--help prints usage and exits 0."""
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage: tmux-menu", result.stdout)


if __name__ == "__main__":
    unittest.main()
