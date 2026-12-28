# KJaddoe's dotfiles

## Maintainer

KJaddoe is the sole maintainer. This is a personal machine setup, published so the config is
readable and so a fresh machine can be rebuilt from it, not offered as a product: there is no
support commitment and nothing here is triaged. Fork it and change what you need.

# PHILOSOPHY

> Philosophical stuff about this dotfiles structure, decisions, etc..

## Why?

I was a little tired of having long alias files and everything strewn about
(which is extremely common on other dotfiles projects, too). That led to this
project being much more topic-centric. I realized I could split a lot of things
up into the main areas I used (git, system libraries, and so on), so I
structured the project accordingly.

## Decisions

### Default `EDITOR` and `PROJECTS`

The default `EDITOR` is `nvim` (neovim); `VEDITOR` is `code`. You can change either by adding your
custom override to that variable in `~/.localrc`.

`PROJECTS` is default to `~/projects`. The shortcut to that folder in the shell
is `c`. You can override this default in `~/.localrc`.

### Topical

Everything's built around topic areas. If you're adding a new area to your
forked dotfiles (say, "Erlang") you can simply add a `erlang` directory and
put files in there. Anything with an extension of `.zsh` will get automatically
included into your shell.

### Naming conventions

There are a few special files in the hierarchy:

- **bin/**: Anything in `bin/` will get added to your `$PATH` and be made
  available everywhere. Currently `dot_update` (see [Updating](#updating)), `myip`,
  `new-project`, `open-project`, `tmux-menu` and `tmux-workspace` (see [Tmux](#tmux)), and
  `org-templates-check` (see `docs/architecture.md`).
- **topic/\*.zsh**: Any files ending in `.zsh` get loaded into your
  environment.
- **topic/path.zsh**: Any file named `path.zsh` is loaded first and is
  expected to setup `$PATH` or similar.
- **topic/completion.zsh**: Any file named `completion.zsh` is loaded
  last and is expected to setup autocomplete.
- **topic/install.sh**: Any file with this name and with exec permission, will
  ran at `bootstrap` and `dot_update` phase, and are expected to install plugins,
  and stuff like that.

### ZSH plugins

This project uses the [Powerlevel10k][powerlevel10k] prompt with the [Powerline font][powerline font] and status bar (which is awesome!) and some other
[zsh plugins](/antidote/zsh_plugins.txt). All of them managed by [Antidote][antidote].

[powerlevel10k]: https://github.com/romkatv/powerlevel10k
[antidote]: https://antidote.sh/
[powerline font]: https://github.com/powerline/fonts

### Compatibility

macOS and Ubuntu are the supported platforms, both first-class. `_system/install.sh` exits with an
error on any other OS, including non-Ubuntu Linux distributions. WSL works where it presents as
Ubuntu.

# Installation

## Prerequisites

`git`, `zsh`, `python3` and `sudo` must be present before bootstrapping; everything else is
installed for you. On macOS the Xcode command line tools cover the first three.

## Clone location

**The repo must live at `~/dotfiles`.** The path is hardcoded in `zsh/zshrc` (`DOTFILES`), the
autoupdate crontab entry, and `git/gitconfig.local`. Cloning elsewhere will half-work in ways that
are annoying to debug.

```sh
git clone <this-repo> ~/dotfiles
cd ~/dotfiles
script/bootstrap
```

`script/bootstrap` installs everything: it runs the `_system` Ansible provisioning, links configs
with Dotbot, and executes every topic's `install.sh`.

## Symlinking

Symlinking is handled by [Dotbot](https://github.com/anishathalye/dotbot), which cleans dead links,
links the dotfiles into `$HOME`, and runs shell commands. Its configuration lives in
`dotbot.conf.yaml`. See `docs/architecture.md` for why provisioning and symlinking are separate.

## Updating

`bin/dot_update` (on `$PATH` as `dot_update`) pulls the latest dotfiles, syncs submodules, re-runs
every `install.sh` via `script/install`, and updates the zsh plugins.

**This can also run automatically, opt-in.** Set `DOTFILES_AUTOUPDATE=true` before bootstrapping (or
before running `dot_update` by hand) and `autoupdate/install.sh` registers a crontab entry that runs
`dot_update` **every two hours**, logging to `$TMPDIR/dot_update.log`, so the machine pulls and
re-applies dotfiles changes on its own. Without it, nothing is scheduled, so trying the repo out
never touches your crontab. Remove an existing entry with `crontab -e` if you enabled it and no
longer want it.

Because it runs unattended, the update **fast-forwards or does nothing**: it never rewrites
history or touches work in progress. It skips the pull, and says so in the log, when:

- you are not on the default branch;
- the working tree is not clean;
- the update channel is unreachable;
- local commits have diverged from upstream ones.

That last case needs a real merge, and it stays a decision for a human at a terminal. Run
`dot_update` yourself, or merge by hand, when you see it skipped. The rest of the update
(submodules, `script/install`, zsh plugins) runs either way.

## Testing

`script/test` is the end-to-end check. It is **destructive**: it copies the repo over `~/dotfiles`,
overwrites your global git identity, and runs a full bootstrap, so it is meant for a throwaway
machine or CI, not your working setup.

For the hook unit tests alone (safe to run anywhere, and what CI runs on every push and pull
request), run `script/test-hooks`; see `docs/architecture.md` for the per-suite dev commands
(parallel runners, formatting, linting).

## Tmux

The `tmux` Ansible role installs tmux (apt on Ubuntu, Homebrew on macOS) and clones [TPM](https://github.com/tmux-plugins/tpm) to `~/.tmux/plugins/tpm`. To install the plugins themselves, press `prefix + I` once in tmux. The prefix is `ctrl + b`.

Copy mode (`prefix + [`) uses vim keys: `v` starts a selection, `V` selects lines, `ctrl + v` toggles a block selection and `y` yanks to the system clipboard. `prefix + v` opens the current pane's whole scrollback read-only in nvim, in a popup; `:q` closes it.

`prefix + P` runs `open-project` in a popup: fzf over every git repo up to four levels below `$PROJECTS`, plus each top-level folder there that holds no repo, with the recent commits as preview. Picking one opens it with `tmux-workspace`, below. Every project gets a new window and so a fresh claude; clear the context yourself when you switch tasks inside one window.

`prefix + Space` runs `tmux-menu`: a menu of every prefix key, read from the running server each time, so new bindings and plugin keys show up without editing anything. The first menu lists the groups (windows, panes, sessions, copy, other); a key's group follows the command it runs, and anything not recognised lands in other. Each entry shows its full keystroke and its description, or its command when it has none, and pressing the key runs it. `Up`, `Down` and `Tab` are the exception: they move around the menu, and `Enter` runs the highlighted entry. A key that repeats (such as resizing) reopens its group after it runs, and a group too tall for the terminal is split into pages, with `Tab` for the next one. `Space` itself no longer cycles layouts; `select-layout` keys `M-1` to `M-7` still pick one.

`tmux-workspace <dir> [prompt...]` opens a window named after `<dir>` (or `-n name`) with `claude` on the left, given the prompt if any, and a shell on the right, both in `<dir>`. A new tmux session turns its first window into `Dotfiles`, the same layout in `~/dotfiles`, unless a window named `Dotfiles` already exists anywhere on the server, so only the first terminal of the day gets it, and the next new terminal does after you kill that window.

## Shell

The zsh prompt runs in vi mode. The cursor is a beam in insert mode and a block in normal mode. `ctrl + a`/`e`/`k`/`u`/`w` keep their emacs meaning in insert mode, and `v` in normal mode opens the current command in nvim. `man` pages open in nvim (`MANPAGER='nvim +Man!'`).

History keeps every command from the last 90 days in `~/.zsh_history`, with timestamps, shared live across shells. Only back-to-back repeats are collapsed, so the file shows how often you really run something; start a command with a space to keep it out. Once a day, the first new shell runs `zsh-history-prune` to drop older entries, under the same `fcntl` lock zsh takes for its own writes (`HIST_FCNTL_LOCK`), and touches `~/.zsh_history.pruned` to mark the day. Delete that file to force a prune on the next shell.

## Claude Code

The `claude` topic installs [Claude Code][claude-code] and restores the global config. Its `install.sh` installs the binary, then adds the configured marketplaces and plugins. Dotbot symlinks `settings.json`, `CLAUDE.md`, `keybindings.json`, `hooks/`, `memory/`, `skills/` and `templates/` into `~/.claude`, so they stay in sync with the repo. You will need to authenticate once with `claude` on a new machine.

[claude-code]: https://github.com/anthropics/claude-code

# Personalization

> How to add custom configuration without messing the local repository

## For the shell itself

You can add anything you want (secret stuff, for example), to the `~/.localrc`
file.

## For git

You can just change the default `~/.gitconfig` file, since it includes the
dotfiles managed one.

## For ssh

You can edit the `~/.ssh/config.local` file.
