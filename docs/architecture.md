# Architecture

> Why, not what. The config files are authoritative; this captures how they relate.

## Overview

Two independent halves, run in sequence by `script/bootstrap`:

1. **dotfiles (symlink) side**: topic folders at the repo root, linked into `$HOME` by
   [Dotbot](https://github.com/anishathalye/dotbot) per `dotbot.conf.yaml`.
2. **`_system/` (Ansible) side**: `_system/main.yml` provisions the actual tools/packages
   (languages, CLIs, databases) via one role per tool. This is the machine setup; the symlink
   side is the config those tools read.

Split rationale: provisioning (install software, idempotent, needs root on Linux) is a different
concern from config (symlink dotfiles, no root). Keeping them separate lets either run alone.

## Components

- **Topic folders** (`git/`, `node/`, `claude/`, …): one per area. Files are picked up by
  convention, not by an explicit manifest:
  - `*/*.zsh` are sourced by `zsh/zshrc` (glob `$DOTFILES/*/*.zsh`).
  - `*/path.zsh` loads **first** (set up `$PATH`), `*/completion.zsh` loads **last**.
  - `bin/*` is added to `$PATH`. A script named `git-<name>` there becomes the `git <name>`
    subcommand for free, so that's the home for git helpers with real logic (`bin/git-gone`),
    since a `gitconfig.local` alias is a config string and so invisible to shellcheck and tests.
  - `*/install.sh` (executable) runs at bootstrap and `dot_update`.
- **`dotbot.conf.yaml`**: the symlink manifest and **sole owner of plain config symlinks**:
  maps in-repo paths to `~/.foo` targets. Add a new linked config here, and point the tool's
  setting at the `~/.foo` home path (not the in-repo path), mirroring `~/.gitignore`.
- **`_system/`** is the Ansible side: `main.yml` (role list), `roles/<tool>/`, `requirements.yml`,
  `hosts.ini`. `should_be_root` is true except under Homebrew (macOS). Roles provision software;
  they do **not** symlink plain configs (that's dotbot's job, see ADR 0001). The exception is
  `ssh`, whose link carries mode + backup logic dotbot can't express (`~/.ssh` at `0700`, and
  the in-repo `ssh/config` stripped of group/other write, which ssh otherwise rejects).
- **`nvim/`**: `config/` is symlinked to `~/.config/nvim`, and plugins are managed by lazy.nvim.
  `config/lazy-lock.json` is **tracked**, so a fresh machine installs the same plugin commits this
  one runs rather than whatever each plugin's HEAD is that day. Treat it as a lockfile: commit it
  when you deliberately add or update a plugin, and see `claude/memory/` on why `Lazy! sync` is the
  wrong verb for adding one.
- **`git/`**: `templates/` holds everything the git topic ships as a starting point:
  `templates/hooks/` is the deployed `pre-commit` hook (dotbot-symlinked, see Git commit hook below);
  `templates/issues/` (`bug.md`, `feature.md`, `question.md`, `tech-debt.md`, `chore.md`) and
  `templates/pull-request.md` are content skeletons that only Claude reads, not symlinked anywhere and
  not something GitHub auto-loads (it only picks up templates from `.github/` or repo root, not
  `git/`). These coexist safely with `hooks/` because `core.hooksPath` reads `hooks/pre-commit` as one
  specific file, not the directory wholesale (`init.templateDir` is deliberately unset, see below), so
  neither markdown template ever ships anywhere a hook would. `CLAUDE.md` points at both by absolute
  path (`~/dotfiles/git/templates/issues/`, `~/dotfiles/git/templates/pull-request.md`), since
  `README.md`'s "repo must live at `~/dotfiles`" convention is what makes those paths resolve
  regardless of which project a session is working in.
  `templates/org/` mirrors, at the same paths, the organization-neutral files of an organization's
  `.github` repository: its default community health files, the reusable Claude review, secret
  scan and duplicate code workflows, the CI workflow templates, the Dependabot starter, and that repository's own lint
  workflow and yamllint config. Files that name the organization (its profile README, the caller
  templates for the reusable workflows) stay out, as this repo is public. `bin/org-templates-check` diffs every copy,
  plus `templates/pull-request.md`, against that repository, named by `ORG_TEMPLATES_REPO` (see
  `configuration.md`); edit upstream first, then copy here.
- **`claude/`**: global Claude Code config, symlinked into `~/.claude/` (`settings.json`,
  `CLAUDE.md`, `hooks/`, `memory/`, `skills/`, `keybindings.json`, `templates/`). `templates/`
  holds starter scaffolding, currently `docs-pointer/`: a `CLAUDE.md.template`, a `docs/`
  skeleton, and its own `README.md` carrying the apply steps (copy, then replace the `{...}`
  placeholders); don't copy the directory wholesale. `hooks/` enforce CLAUDE.md rules the harness
  can check mechanically rather than trusting the model to remember. See `docs/configuration.md` for
  their switches (ADR 0002 covers why hooks rather than prose alone). `docs-coverage-floor.py` and
  `duplicate-symbols.py` also run standalone (`--path`), because a documentation coverage floor and
  a duplicated symbol are repo properties rather than session events, so CI can gate them too.
  `_hookutil.py` holds what the hooks share: git helpers, shell-command patterns, the approval
  decision shape, and the `gh` write-classification the gh gate and the attribution guard both
  read; the leading underscore marks it as internal to the directory, and `settings.json` never
  invokes it. The repo-root `CLAUDE.md`
  (this trial) is separate: it is repo-level project instructions, not the global config.

## Python tooling (hooks)

Hooks are plain Python 3, no third-party runtime dependencies, since they must work on a freshly
bootstrapped machine before anything is installed.

| Task       | Command                                                                      |
|------------|------------------------------------------------------------------------------|
| Test hooks | `unittest-parallel -t claude/hooks/tests -s claude/hooks/tests --level test` |
| Test git   | `unittest-parallel -t git/tests -s git/tests --level test`                   |
| Test tmux  | `python3 -m unittest discover -s tmux/tests`                                 |
| Test zsh   | `python3 zsh/tests/test_history_prune.py`                                    |
| Test nvim  | `python3 nvim/tests/test_lint.py`                                            |
| Test sql   | `python3 nvim/tests/test_sql.py`                                             |
| Format     | `black claude/hooks/ git/tests/ nvim/tests/ tmux/tests/ zsh/tests/`          |
| Lint       | `pylint claude/hooks/ git/tests/ nvim/tests/ tmux/tests/ zsh/tests/`         |

`script/test-hooks` runs the hook suites (`claude/hooks/tests/`, `git/tests/`, `tmux/tests/` and
`zsh/tests/`) standalone.
`script/test` calls it first, before its (destructive) bootstrap steps, and
`.github/workflows/hook-tests.yml` calls it on every push and pull request, on both Ubuntu and
macOS.

`script/test-powershell.ps1` lints every `.ps1` under `script/` with PSScriptAnalyzer;
`.github/workflows/powershell.yml` calls it on every push and pull request, on Ubuntu only: static
analysis gives the same result on every OS.

`nvim/tests/` is the exception it does **not** run. Those tests drive a real headless nvim against
`nvim/config`, so they need nvim, an installed plugin set and pylint on PATH, while the hook suites
deliberately need nothing but python3 and git, which is what makes them safe to run before the
bootstrap. They skip cleanly when any of that is missing. They point `XDG_CONFIG_HOME` at the in-repo
config rather than `~/.config/nvim`, so they cover this repo whether or not dotbot has run.

`git/tests/` covers the shipped git `pre-commit` hook (see below), `bin/git-gone` and
`bin/org-templates-check`, the last with `gh` stubbed so it needs no network. It lives outside
`git/templates/` so dev-only tooling stays out of what actually gets deployed (`hooks/pre-commit`)
and out of the unrelated `issues/` content templates it now sits beside. The suite neutralises
`GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` and works in throwaway repos, so unlike `script/test` it
cannot touch your real git config.

`tmux/tests/` covers `bin/open-project`, `bin/tmux-menu` and `bin/tmux-workspace`, sharing their fakes through
`tmux/tests/stubs.py`. Logging stubs for `fzf` and `tmux` go first on `PATH`, so it needs no
terminal and no tmux server, and never creates a window in your session. The `session-created` hook in `tmux/tmux.conf` that opens the
Dotfiles window is not covered by it; two quoting traps there are easy to reintroduce. tmux expands
`${...}` itself when it parses the hook and rejects the shell's `${VAR:-default}` form, which drops
the whole hook, and the `#{window_name}` format must stay quoted, because `sh` reads a word starting
with `#` as a comment and silently cuts the rest of the command.

`zsh/tests/` covers `bin/zsh-history-prune` against throwaway history files with a real zsh, and
skips when zsh is not installed. The prune depends on `HIST_FCNTL_LOCK` in `zsh/config.zsh`:
without it zsh ignores the `fcntl` lock and an append can race the in-place rewrite. With it, a
per-command append waits for the lock, but an explicit `fc -A` gives up instead of waiting.

`pyproject.toml` at the repo root holds the shared `black` / `pylint` settings (line length 100)
so formatting is reproducible across machines. The tests themselves import nothing but stdlib
`unittest`, so `python3 -m unittest discover -t <dir> -s <dir>` runs any suite on a machine with
nothing installed. `unittest-parallel` only discovers and runs them, across all cores by default;
it is a faster runner, never something a test imports. `black`, `pylint` and `unittest-parallel`
are dev-only; none is needed to run a hook.

`--level test` is what makes the git suite worth parallelising: it is one module, so the default
module-level split leaves it serial.

Its pylint `init-hook` puts `claude/hooks/tests` on the path so the suites' `_harness` import
resolves. The path is relative, so run the lint command from the repo root.

## Git commit hook

`git/templates/hooks/pre-commit` reaches every repo on this machine through `core.hooksPath`, set in
`git/gitconfig.local` to `~/.git-templates/hooks`. That path is a dotbot symlink to `git/templates` in
this repo, so `~/.git-templates/hooks` resolves to `git/templates/hooks` and git runs the working-tree
file itself: editing the hook changes it everywhere at once, with no copy to refresh and no repo left
behind on an older version.

A repo that sets its **own** `core.hooksPath` overrides the global one and gets no hook from here.
That is how husky projects keep their hooks, and it is the only exception.

`core.hooksPath` also replaces `.git/hooks` entirely, so a `pre-commit` sitting in a repo's
`.git/hooks` is ignored while the global setting is in force. Copies left there by an earlier setup
are inert, not competing.

This is why `init.templateDir` is **not** set: a template's contents only ever get copied into repos
created after the setting existed. That would have left the dotfiles clone itself, made before dotbot
links the config, permanently without a hook, and every existing repo pinned to whatever the hook
looked like on the day it was created. `core.hooksPath` instead reads `hooks/pre-commit` off the
working tree on every invocation, one specific file rather than a directory copy, which is also why
`git/templates/issues/` (above) can sit beside `hooks/` without its content shipping into every new
repo.

It enforces the format+lint half of the definition of done on staged files: whitespace errors, then
betterleaks, prettier/eslint, black/pylint, shellcheck, `zsh -n`, stylua/selene, csharpier, hadolint,
markdownlint, yamllint and jscpd. Each tool runs only when it is **installed AND the project configures
it**, so it stays silent in repos that haven't opted in. It checks, never rewrites what you staged.
Bypass with `SKIP_HOOKS=1 git commit …`.

jscpd (duplicated code, opted into with a `.jscpd.json` at the repo root) is the one gate that scans
the whole repo rather than the staged files: its `threshold` is a percentage of the whole repo, so a
staged subset would be measured against the wrong total. It skips `.gitignore`d paths by itself, and
a `.jscpd.json` without a `threshold` never fails.

**Secret scanning is the one gate with no opt-in.** Every other tool waits for project config, because
formatting is a matter of taste that a shared repo gets to decide. A committed credential is not:
it is the single mistake no later gate can undo, since rewriting published history does not unpublish
the secret. So it runs wherever it is installed. It reads the staged diff
(`betterleaks git --staged`), takes well under a second, and needs no network.

The tool is `betterleaks`, not the better-known `gitleaks`, because gitleaks' own README declares it
feature complete (security patches only) and points at betterleaks, written by the same authors
including the original one. The CLI is a drop-in: same `git --staged` invocation, same exit codes, and
it still reads `GITLEAKS_CONFIG`. Picking the frozen tool would have meant adopting a dependency with
a known end date.

Two detection rules are load-bearing. ESLint is detected by flat config only (`eslint.config.*`);
`.eslintrc*` was removed in ESLint 9 and matching it would gate on a file ESLint no longer reads. C#
is checked with `csharpier`, the same tool that formats it on save; `dotnet format` is a different
formatter, and gating with one while formatting with the other fails the hook on correct code.

Most tools select files by extension, but shell scripts are commonly extensionless (`bin/git-gone`),
so shellcheck additionally picks up any staged file with no extension whose shebang names a shell it
can parse: `sh`, `bash`, `dash`, `ksh`, directly or via `env`. `zsh` is excluded because shellcheck
cannot parse it, and neither can `shfmt`, so zsh has no linter or formatter at all. `zsh -n`, a
syntax check, is the only gate available for it; that is worth having because a parse error in a
sourced file breaks *every new shell*, not just the script. It matches `*.zsh`, `zshrc` and `zshenv`
by name only, so extensionless zsh scripts are not covered, unlike the shellcheck shebang scan.

Tests are deliberately excluded: a hook slow enough to be bypassed enforces nothing.

It also prints the matching audit command (`npm audit`, `pip-audit`, `dotnet list package
--vulnerable`) when a staged path is a dependency manifest. These are **notices, not gates**: they
never fail the commit, because a real audit needs the network and would be bypassed on the first slow
day. A `pyproject.toml` only counts when it actually declares dependencies, so config-only ones (like
this repo's) stay quiet.

## Editor formatting and linting

`conform.nvim` formats on save (`nvim/config/lua/user/plugins/init.lua`), falling back to the LSP for
any filetype it has no formatter for. Indent width is **not** set there: `shfmt` and `csharpier` both
read `.editorconfig`, so `~/.editorconfig` (from `editorconfig/editorconfig`) is what decides it.
That file is `root = true` in `$HOME`, so it applies to every project below it that has none of its
own. This repo adds a non-root `.editorconfig` so its own extensionless scripts in `bin/`, `script/`
and `git/templates/hooks/` get the same 4-space indent as its `*.sh` files.

Linting is LSP-first. `nvim-lint` is wired only to the filetypes no enabled language server already
covers, because running both would double every diagnostic:

| Language   | Linted by                         | Runner    |
|------------|-----------------------------------|-----------|
| JS/TS      | `eslint`                          | LSP       |
| Shell      | `shellcheck`, via `bashls`        | LSP       |
| C#         | Roslyn analyzers, via `roslyn_ls` | LSP       |
| Lua        | `lua_ls` diagnostics              | LSP       |
| Ansible    | `ansible-lint`, via `ansiblels`   | LSP       |
| Python     | `pylint`                          | nvim-lint |
| Dockerfile | `hadolint`                        | nvim-lint |
| Markdown   | `markdownlint-cli2`               | nvim-lint |
| YAML       | `yamllint`                        | nvim-lint |

Python needs `nvim-lint` because `jedi_language_server` publishes at most one diagnostic per file (a
syntax error) and does no rule linting. `yaml.ansible` buffers keep their exact filetype, so
`yamllint` does not fire on files `ansiblels` already lints.

XML is formatted by the `lemminx` language server, installed by the `neovim` role, through conform's
`lsp_format`. `xmllint --format` is not used: it injects an `<?xml …?>` declaration into files that
lack one, which would rewrite every `.csproj` on first save. C, C++, Go, PHP, Rust and Swift are
likewise formatted by their language server. Each LSP-formatted filetype needs its own
`formatters_by_ft` entry: without one, conform resolves it to the trim-only `"_"` entry and never
falls back to the LSP.

## Other languages

Python is the only language here with a repo-level formatter, linter, and test command. The rest have
tooling present but no repo-level command, so running them over this repo is manual:

| Language | Tooling present                                    | Configured?                   |
|----------|----------------------------------------------------|-------------------------------|
| Shell    | `shellcheck` + `shfmt` (each its own ansible role) | Linter gated, shfmt manual    |
| Lua      | `stylua` (own topic), `selene` (own topic)         | Command below, gated          |
| zsh      | none exists, `zsh -n` only                         | Syntax gated, never formatted |
| Ansible  | 40 roles under `_system/`                          | `ansible-lint` in-editor only |
| YAML     | `yamllint` (`.yamllint`)                           | Gated repo-wide               |
| Markdown | `markdownlint-cli2` (`.markdownlint-cli2.jsonc`)   | Gated repo-wide               |

109 `ansible-lint` findings remain across `_system/`, so that is reported in the editor but not yet
gated. zsh is the second-largest filetype here (26 files) and the only one with no formatter and no
linter in existence: `shfmt` and `shellcheck` both refuse to parse it, so a syntax check is the
ceiling, not a placeholder for something better.

`yamllint` covers those same ansible files and **is** gated. Its config raises
`braces.max-spaces-inside` to 1, because the default of 0 rejects the `{{ var }}` spacing every
ansible template uses, while a sloppy `{  var  }` still fails. `line-length` sits at 100 to match
`pyproject.toml` and is demoted to a warning, since 37 long lines in working ansible are not worth
blocking a commit over. 73 warnings remain, 37 `line-length` and 35 `truthy`, and warnings do not
fail the gate.

Markdown is gated because `.markdownlint-cli2.jsonc` at the repo root is what switches the hook's
markdown check on: it only runs where a project ships a config. The config governs this repo's own
sources, so like `pyproject.toml` and `.editorconfig` it stays at the root and is not linked into
`$HOME`. `.yamllint` is the same arrangement for YAML: shipping it is what turns that check on, and
it stays at the root for the same reason.

`ignores` excludes only what this repo carries but does not author: vendored `dotbot/`.
`claude/memory/` and `claude/CLAUDE.md` are symlinked into `~/.claude/` as payload, but they are
authored here, so they are linted like everything else: the files that state the conventions are
held to them. The cost is that a memory rewrite now has to pass the gate to be committed.

Three rules are off because they contradict conventions here rather than
catching defects: `MD013` (line length: the skills mix prose wrapped at ~100 with deliberately
unwrapped lines), `MD025` (the README's `PHILOSOPHY` / `Installation` / `Personalization` headings
are top-level by design), and `MD041` (`git/templates/pull-request.md` correctly opens with a form
field, not a heading). Everything else is on, including `MD060`, which enforces the aligned-table
convention mechanically.

Lint markdown with:

```sh
markdownlint-cli2 "**/*.md"
```

Lint YAML with:

```sh
yamllint _system/ dotbot.conf.yaml
```

Lint shell with:

```sh
git ls-files | grep -E '\.(sh|bash)$|^script/|^bin/' | xargs shellcheck
```

Lint Lua with:

```sh
selene --config selene/selene.toml nvim/config/lua/
```

`--config` is not optional: selene reads `selene.toml` from the working directory only and does **not**
search parent directories, so it cannot find a config held in a topic folder on its own. That is why
`selene/` is a topic folder but *not* a dotbot symlink: a `~/selene.toml` would only ever apply when
the shell sits in `$HOME`, unlike `~/.editorconfig` and `~/.prettierrc.json`, whose tools do search
upward. The `pre-commit` hook passes `--config` for the same reason, accepting either a root
`selene.toml` (selene's own convention, preferred) or `selene/selene.toml` (this repo's layout).
`vim.toml`, the standard library `selene.toml` names, is resolved relative to the config file, so the
two must stay side by side.

The zsh files are excluded on purpose: shellcheck cannot parse zsh. `bin/` is listed explicitly
because its scripts are extensionless and the glob alone would miss them; the `pre-commit` hook
covers the same files by reading shebangs instead, which works in any repo rather than only this
one. The shipped hook and `bin/` are clean, but 14 findings (1 error, 4 warnings, 9 notes) remain in
older `install.sh` scripts, so this is **not** wired into `script/test` yet; doing that means fixing
those first.

Closing the remaining gaps means adding the config and a command here, not just installing the tool.

## Cross-repo / external relations

- **Antidote** manages zsh plugins from `antidote/zsh_plugins.txt`; **Powerlevel10k** is the
  prompt (`powerlevel10k/p10k.zsh`).
- **Dotbot** is a git submodule (`dotbot/`).
- Per-machine secrets/overrides stay out of the repo: `~/.localrc` (shell), `~/.gitconfig`
  (includes the managed one), `~/.ssh/config.local`.

## Conventions worth knowing

- **mac/Linux parity**: every change must work on both; never add a mac-only assumption without
  a Linux path. Ansible keys off `ansible_pkg_mgr` (`brew` vs not) / `ansible_facts.os_family`.
- **tmux status bar**: native tmux config in `tmux/tmux.conf`, with no status-bar plugin (see
  ADR 0003). It sits **after** the `run '~/.tmux/plugins/tpm/tpm'` line, because TPM loads plugins
  at that point and styling set before it can be overridden. Parts that need a shell are standalone
  scripts in `bin/` (`tmux-battery`, `tmux-git-branch`), invoked by name from `#()` and so resolved
  through `$PATH`, so they render empty rather than erroring if the tmux server's environment lacks
  `bin/`. `tmux-git-branch` shortens a name over 32 characters to its first and last twelve around
  an ellipsis, mirroring powerlevel10k's truncation of the same branch so the prompt and the bar
  agree, and so one long branch cannot consume the whole `status-right-length` budget. Colours are
  kanagawa-wave hexes, matching nvim's colorscheme and Ghostty's built-in `Kanagawa Wave` theme.

## Adding a tool

Most tools take two edits: a topic folder (config, linked via `dotbot.conf.yaml`) and a
`_system/roles/<tool>/` role added to `_system/main.yml` (install). A role is structured
mac/Linux-parallel, branching on `ansible_facts.os_family`:

- **macOS**: `homebrew:` / `homebrew_cask:` / `homebrew_tap:`.
- **Debian/Ubuntu**: `apt:`. For a package in the base repos that's the whole story; for a
  vendor apt repo, follow the keyring + deb822 recipe below.

Config files a tool reads stay in dotbot, not the role (see ADR 0001); `ssh` is the only role
that symlinks, because its link carries mode + backup logic dotbot can't express.

An app that writes its own state into its config file is **seeded** instead: the role copies a starter
file only when none exists. `bruno` does this, because Bruno writes through a symlink and its
`preferences.json` can hold local paths and proxy or certificate credentials. Settings changed in the
app therefore stay on that machine, and editing the seed does not affect a machine that has the file.

### Vendor apt repository recipe

`apt_key` and `apt_repository` are **deprecated** (removed in ansible-core 2.25), so don't use
them. Per role, on Debian:

1. Install prerequisites including **`python3-debian`** (required by `deb822_repository`).
2. Ensure the keyring dir: `file: path=/etc/apt/keyrings state=directory mode=0755`.
3. Fetch the signing key with `get_url` into a keyring file (never the global trusted keyring).
   New roles use `/etc/apt/keyrings/<tool>.asc`; some older roles use `/usr/share/keyrings/`;
   either works, prefer `/etc/apt/keyrings` for new ones.
4. Add the repo with `deb822_repository:`, `name`, `types: deb`, `uris`, `suites`, `components`,
   `architectures`, and `signed_by:` set to the keyring path (it also accepts a key URL, but we
   keep the explicit `get_url` step for consistency and so the key is testable on disk).

Models to copy: `gh` / `mise` (keyring + deb822), `docker` (dearmored `.gpg` key), `powershell`
& `sqlcmd` (shared Microsoft repo). For an Ubuntu **PPA**, `deb822_repository` can't take the
`ppa:` shorthand. Use `command: add-apt-repository -y ppa:<owner>/<name>` (see `neovim`), which
needs `software-properties-common` and handles the key itself.
