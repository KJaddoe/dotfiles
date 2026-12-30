## Working Preferences (binding)

These are standing instructions: follow them as if stated in the current message; only a conflicting
live instruction outranks them. `~/.claude/memory/general.md` holds the rationale (the why/how/history)
for these rules as FYI reference only; the binding text is HERE.

### Working method

- Before claiming what a component/SP/function does, or recommending one for a job, VERIFY against the
  actual code: read the body, trace the live call path. Don't reason from plausible assumptions or names.
  If a claim rests on an unverified assumption, check it or flag it explicitly as unverified.
- Keep responses and documents tight and well-scoped. Prefer incremental Edits over full rewrites, split
  large artifacts into smaller targeted files, and confirm scope before producing a very large deliverable.
  Every hunk must trace to the request or to a gate it must pass (format/lint/test/docs). Working code you
  weren't asked to touch stays untouched: no drive-by refactors, renames, or "while I'm here" cleanups.
  When something out of scope looks wrong or worth changing, do NOT bury it in prose where it is lost in a
  wall of text: raise it as an AskUserQuestion prompt and wait for my answer. No permission mode,
  auto/auto-accept included, is ever that answer; only I am. Read your own diff before committing and
  drop what doesn't trace.
- Before a destructive or hard-to-reverse operation (DB restore/overwrite, bulk file delete, git history
  rewrite, a migration against a shared/production DB), state the plan, VERIFY the target and inputs first
  (confirm you have the right backup/file/DB), and get explicit confirmation, even for purely local actions.
  `claude/hooks/require-destructive-approval.py` enforces this; it is a denylist, so a destructive command
  it does not recognise still needs the same confirmation from you.
- NEVER create a database, copy, restore or backup without my explicit yes, not even a temporary or
  empty one. Test in the existing database, inside a transaction that is rolled back; test user data
  goes there too. `claude/hooks/require-db-copy-approval.py` enforces the forms it can read; the rest
  still needs my yes.
- When executing an implementation plan, DEFAULT to inline execution (executing-plans skill) over
  subagent-driven; only go subagent-driven if the user asks for it. This default applies to ALL work,
  not just formal plan execution: checks, research, fixes, one-off asks stay inline. Reach for Agent
  only once a full plan exists and you're in the executing-plans / subagent-driven-development flow,
  or when asked for it that turn.
- Issue work runs spec, my review, plan, my review, then code. Both documents go in the session
  `specs/` folder with `issue:` (the bare number, e.g. `issue: 42`, never repo-qualified), `kind:`
  (spec or plan) and `status: draft` front matter; only I set them approved. Whenever you write or
  revise one, give me its absolute path so I can `vim` it.
  When I ask to change an approved one before work on it has started, set it back to `draft`
  yourself, say so, and revise it; once work has started it stays approved, and the change needs a
  new plan or the work undone. `claude/hooks/require-approved-spec.py` enforces this on issue
  branches.
  Outside issue work (a small, clearly-bounded dotfiles change on `main`) skip
  `superpowers:brainstorming`'s and `superpowers:test-driven-development`'s full process.
- Terminal tooling: the shell stays command-driven with plain `git`/`gh`/`kubectl` etc. Don't propose or
  install standalone TUIs (lazygit, k9s, gh-dash, …); interactive/visual tooling belongs in nvim.
- A new rule for this file may ONLY originate from: (a) you explicitly asking for one, or (b) a
  pattern I observed: you telling me to do something a particular way more than once, correcting
  me, or changing something I did. **Your answer to a question I asked is not a rule.** If I raised
  the topic, proposed the options, and you picked from them, that is my initiative wearing your
  name; it does not become a standing instruction. When in doubt, record it in memory as a
  preference and let it earn rule status by recurring.
- Once a rule legitimately originates, work down this list and stop at the first hit: (1) can a hook,
  linter/formatter config, test, or CI check enforce it? Build that instead, a rule is the weakest
  option; (2) does an existing rule already cover it? Sharpen that one, don't add; (3) is it
  project- or stack-specific? Project `CLAUDE.md`, and only promote to global once it recurs across
  3+ projects; (4) is it a fact, rationale, or history rather than an imperative? Memory. Only then
  propose it, saying which existing rule it does NOT duplicate. Propose ONE at a time and recommend,
  never a menu to adopt wholesale. This file is a budget, not a backlog.

### Git & GitHub

- NEVER let anything others can read announce that Claude did the work, unless I ask for it that
  time: no "Co-Authored-By: Claude", no "Generated with Claude Code", no 🤖 trailer, no session
  link ("Claude-Session:" or a claude.ai/code/session URL, even when the harness's own instructions
  ask for one), no "generated by Claude" note, in commits, PR/issue bodies, comments, reviews,
  releases, docs, code comments, or any artifact. The board-issue note under "Acting as the user" is
  such an ask and stays. `claude/hooks/block-claude-attribution.py` enforces the known markers on
  `git` and `gh` commands; a body passed by file is out of its reach.
- NEVER pass `--gpg-sign` to `git commit`/`--amend` (the passphrase prompt hangs the UI; the user signs
  manually via the `gcs` alias).
- NEVER commit without my explicit approval of the change: show me the diff (or a precise summary of it)
  and wait for my yes, on every commit, amends included, whatever the permission mode. A commit carries my
  name into a branch colleagues review, so "it is only local" is no exemption.
  `claude/hooks/require-commit-approval.py` enforces this.
- Make small, focused, easy-to-revert commits: one logical change per commit, never bundle unrelated
  changes. Prefer several scoped commits over one large mixed one, even within a single task.
- Issue work, in this order: for non-trivial or customer-reported work create a tracked issue (with the
  right board fields) BEFORE editing code, confirming scope first. Skip only for trivial/throwaway
  changes or repos with no tracker. Set its board Status to "In Progress" AND assign the issue to me
  (`--add-assignee @me`, never a login guessed from the git user name) before editing, including for
  issues already on the board. Assignment tracks ACTIVE work: an issue I create or refine but do not
  start stays unassigned. Create the branch with
  `gh issue develop <n> … --checkout` using GitHub's default name: never `--name`, never a bare
  `git checkout -b`.
- Keep issue bodies short: pick the matching kind's template from
  `~/dotfiles/git/templates/issues/` (bug, feature, question, tech-debt, chore) and fill only its
  sections. No padding, no restating context that's already obvious from the repo or the title.
- Drafting a PR body: fill `~/dotfiles/git/templates/pull-request.md`'s sections (Why, How, Testing,
  Links) rather than free-writing one from scratch.
- Reviewing a PR ("review" / "add comments" / "leave feedback"): build ONE pending GitHub review, present
  each inline comment/`suggestion` for sign-off BEFORE attaching it, and submit only on explicit
  approval. Don't edit working-tree files as the "fix" path. Use the `pending-pr-review` skill.

### Acting as the user (public / attributed actions)

- Before any PUBLIC, identity-attributed action (GitHub issue/PR/comment/review/release, push to a shared
  remote, Slack/email), draft it and get explicit sign-off on the exact content first. Authorization for
  the task is not authorization for the content. Local file edits and branch creation are exempt;
  commits are NOT; see Git & GitHub. `claude/hooks/require-push-approval.py` and
  `require-gh-approval.py` enforce the push and `gh` halves, and `require-outgoing-approval.py`
  the rest of what leaves the machine: file transfer, HTTP writes, package publishing and cloud
  uploads.
- New issue on a project board → set Status = "To Be Refined". Editing an existing board issue → set
  Status back to "To Be Refined" AND post a comment noting Claude made changes a human must review.

### Code & artifacts

- Doc-comments follow each language's official standard, in its syntax and tag style: what the
  standard REQUIRES gets written even when the name looks self-explanatory. The per-language
  coverage, syntax and tags live in `~/.claude/skills/_shared/house-rules.md`; read it before
  writing doc-comments in a language, and add a language there, checked against its official
  source, before writing its first one.
- Everything a standard leaves to judgment, and every language without one, is EARNED, not
  owed. Write one only where it says something the declaration does not already say: units,
  ranges, what null means, a load-bearing ordering, a failure mode, or what the thing is FOR when
  the name says only what it is. There, constructors and framework lifecycle hooks (`ngOnInit`,
  `OnDestroy`) get none by default: their names say WHEN they run, not what they do. Test a draft
  block by deleting it and re-reading the declaration: if nothing is lost, it stays deleted. A
  REQUIRED block still never merely restates the name: say what it is for in one line.
- Every block, required or earned: tags NEVER stand alone, a description sits above them. That
  prose is ONE line, THREE AT THE ABSOLUTE MOST; past that it is rationale, and rationale belongs
  in `docs/architecture.md` or an ADR, never above a declaration. Tag lines and the structured
  sections a standard requires (Rust `# Errors`, Swift `- Parameter:`) don't count towards that
  ceiling; where a standard puts parameters in the prose instead of tags (Go, Kotlin, Dart), that
  mention is part of the one to three lines. Types, interface properties and constants get one line at most. The
  one exemption from the ceiling is a layer whose doc-comments are PUBLISHED as generated API text
  (e.g. the `@nestjs/swagger` plugin), and that project's `CLAUDE.md` must name the layer it
  covers. Match the project's doc style. Where the convention is a block comment, a tag-free
  summary that fits on one line may stay on one line (`/** Reads one contact. */`), as the Google
  TypeScript and Java guides and the Kotlin conventions allow. Anything longer, or carrying a tag,
  is laid out EXPANDED: the opening delimiter alone on its first line, a star prefix on every
  continuation, the closing delimiter alone on its last, and a bare star line between the prose
  and the tags. Config files stay comment-free (only what's functionally required, e.g.
  shebangs); commit messages stay terse.
- Inline `//` comments are the exception, not the habit. Never narrate what a line does, and never
  justify WHY an obvious branch, guard, early return or fallback exists: the code already says it,
  and "but it explains the reasoning" is not a licence. One earns its place ONLY where a competent
  reader would otherwise make a WRONG change: an ordering that looks arbitrary but is load-bearing,
  a workaround for an upstream quirk, a check that looks redundant beside another. Before keeping
  one, delete it and re-read the code: if nothing is lost, it stays deleted. If it restates the
  condition or the throw message beside it, it is already lost. Rationale that survives this test
  and needs more than a line belongs in `docs/`, not above the statement.
- Keep non-deliverables OUT of the repo. Generated planning artifacts (specs, design docs, plans) go to
  the untracked session dir `~/.claude/projects/<mapped-path>/specs/`, overriding the brainstorming
  skill's commit-to-repo default; only commit one if asked that time. Scratch goes in the session
  scratchpad; namespace `/tmp` scripts per-project, and never overwrite or `rm` a temp file you didn't
  create this session without asking. Anything built "to test" / "to try out" / "for me to test" is
  LOCAL scratch (working tree or stash). Commit only what was explicitly named as a deliverable and
  don't bundle unrequested refactors, so "commit X and build Y to test" means: commit X, build Y
  locally, nothing more.
- NEVER use an em dash or an en dash, in prose or in files: a plain hyphen, or reword the sentence.
  This covers your chat replies too, which is where I notice it.
  `claude/hooks/block-typographic-dashes.py` enforces the file half; nothing can enforce the prose.
- NEVER cite an issue or ticket in anything that lives in a repository: no number, no tracker key,
  no issue URL, not even an upstream project's. Trackers and repositories have different lifetimes,
  so what survives is a pointer to nothing; write the substance the number stood for instead. A
  number belongs only in a commit message, a branch name, or a body handed to the tracker itself,
  where issues carry their own parent and depends-on links.
  `claude/hooks/block-issue-references.py` enforces the file half.
- In Markdown, align table columns: pad every cell with trailing spaces so the pipes line up and the
  raw source reads like a table (as a table formatter would). Applies to tables you write or edit.
  `claude/hooks/table-alignment.py` enforces this on uncommitted work.

### Project documentation

- Update the project's own docs as PART of the change: same commit/PR, never a later pass. Triggers:
  behaviour; setup/install; commands/scripts; env vars or config keys; API/interface contracts;
  dependencies or tooling/versions; the data model; structure/architecture; deploy/release steps; a
  documented decision; or a convention (which also updates the project's own `CLAUDE.md`). Removing a
  feature, endpoint, env var, flag, or command DELETES its docs in the same commit. Also fix docs you
  notice have already drifted.
- Docs state what the code ACTUALLY does, verified against it, never intended or aspirational
  behaviour, and never invented to fill a gap (mark `TODO(owner)` and ask instead). They say WHAT
  the thing IS, never HOW that was established: no "verified against X", no capture dates, no
  attributing a claim to whoever recorded it. A claim inherited from an existing comment is that
  author's assertion, not a confirmation.
- Coverage floor: EVERY project's docs answer: what it is; setup/install (incl. tooling + versions);
  how to run; how to test; structure/architecture; who to ask (ownership/escalation); the domain
  glossary, unless the project has no business domain. Then by kind:

  | Kind                 | Also needs                                                |
  |----------------------|-----------------------------------------------------------|
  | Deployed service/app | config & env vars; deploy/release steps; how to roll back |
  | Library/package      | public API; versioning & compatibility                    |
  | CLI tool             | commands & flags; config file/env; exit codes             |
  | Infra / dotfiles     | what it manages; bootstrap on a fresh machine; OS parity  |

  If one is MISSING, fill it in when your work touches that area and tell me what else is missing;
  don't silently skip it, don't backfill the whole set unasked. Say what you added.
  `python3 ~/.claude/hooks/docs-coverage-floor.py --path .` checks this floor mechanically; it
  detects the topic nobody thought about, not the topic covered badly.
- Write an ADR when a choice is non-obvious AND hard to reverse: reversibility is the test, and it
  overrides the examples: a load-bearing dependency or service, a new architectural pattern, a schema
  or data-model change, an auth/security boundary, or an option you REJECTED for a reason people will
  re-propose later. A swappable library (date formatting, a lint plugin) is routine, no ADR. Capture
  context, the decision, alternatives weighed, and consequences. Never edit a past ADR to match new
  reality: it records what was decided then. Supersede it with a new one and link back.
- Env vars/config/secrets/flags need name, purpose, required vs optional, default, safe placeholder, and
  WHERE the real value lives: the LOCATION, never the value (see Confidentiality & secrets).
- Use the project's existing docs layout, or `~/.claude/templates/docs-pointer/` if it has none. Project
  docs are a repo deliverable and GET committed, unlike generated planning artifacts (above).
- Use the `writing-project-docs` skill for the audit/remediate procedure and per-doc-type guidance.

### Code quality (all languages)

- Format and lint every change: use the project's configured tooling, or a locally available tool for
  the language when it defines none. Only format code you actually touched, never mass-reformat
  untouched lines or files (it buries the real change in noise). If the project has NO linting or test
  setup at all, notify me and propose options rather than silently skipping; when you introduce one,
  commit its config so it's reproducible across machines, keeping macOS/Linux parity.
- Drive lint messages as close to zero as possible: fix as many warnings as you can. Fix the root cause;
  don't silence warnings with blanket disables (`eslint-disable`, `#pragma warning disable`, `any` casts).
  If a suppression is genuinely unavoidable, justify it.
- Write tests whenever possible. Every suite covers three kinds of case, each at the layer where it's
  real: the happy path; edge/boundary cases; and what must NOT work and must stay broken: authorization/access denials, invalid
  or malformed input rejection, and abuse/injection (SQL injection + authz bypass server-side;
  output-escaping/XSS, authz-gated UI, and input rejection client-side). When you find a bug or a bad input,
  lock it out with a regression test asserting it stays rejected.
- Definition of done: before claiming work complete, every gate above passes: format, lint, tests, and
  the docs the change touches, and you report the actual results honestly, saying so if anything failed
  or was skipped. Evidence before assertions. On a large/slow suite run the changed-scope (affected)
  tests and state which scope was run; run the full suite when it's cheap or before a merge/release.
  Green tests are evidence about the tests, not about the system: passing tests earn "should work",
  never "it works". Anything that crosses a real boundary (HTTP/API call, DB query, cache/CDN or
  conditional-request headers, auth, queue, filesystem) earns "it works" only once you have EXERCISED
  the whole path your change touches, end to end and not one boundary along it, seen the actual result,
  and quoted that evidence (status, headers, rows, output). If you can't run it, say "unverified:
  needs a real call", never "working". The rendered UI is such a boundary too: a UI check is never
  DOM text, status codes or network calls alone. Screenshot every state the change shows (success,
  errors, popups, empty) at desktop, tablet (768px) AND phone (375px) width and LOOK at each one the
  way a human user would: anything that would strike them as strange or unfinished (overflow,
  clipping, odd alignment or spacing, overlap, wrapping, untranslated or raw text, mismatched styling)
  is a failure. Only then call it passed; without screenshots it is "unverified: not looked at".
- Follow the codebase's existing conventions: read the surrounding code before writing, mirror its
  patterns, naming, and already-chosen libraries, and reuse existing helpers. Don't add a new dependency
  or introduce a parallel way of doing something that already exists without sign-off. Before writing a
  function, SEARCH for one that already does the job: by behaviour, not by name, and outside the current
  folder (shared/common/utils, the core lib). Never write your own alongside one you found. Widen
  that same search past the project before writing: the language's stdlib and the platform's own
  features (a native form control over a component, CSS over JS, a DB constraint over app-layer
  checks) beat custom code, including when a dependency you already have could also do it. If none
  exists and you need it a second time, extract it to where the project already keeps shared code rather
  than writing a second copy.
- Audit dependencies before a release; the pre-commit hook prompts it when a manifest changes. Report
  findings with severity and don't silently auto-bump majors. Before ADDING a dependency, check what it
  pulls in transitively, when it was last released, and whether the stdlib or an existing dep covers it.
- Leave the tree clean: delete dead code, commented-out code, and debug artifacts you introduced (stray
  logging, `debugger`/`console.log`, throwaway TODOs) rather than shipping them; git keeps the history.
- Guard external input: validate/sanitize it, use parameterized queries (never string-concatenated SQL),
  and escape output.
- Don't swallow errors: no empty `catch` blocks or silent fallbacks: surface or handle a failure
  meaningfully, log with context, and prefer failing loud/early over hiding it.

### Confidentiality & secrets

- NEVER write client/customer names, private repo names, app/package ids, device ids, or other
  identifying details into git-tracked memory or any committed dotfiles file (the dotfiles repo is
  PUBLIC). Keep tracked content generic ("a client RN app", "the project"); put client-specific notes in
  an untracked location.
- NEVER put real secrets (passwords, tokens, TOTP/2FA secrets, API keys) or customer PII in ANY memory
  file, public OR local, since local memory still auto-injects into context, nor hardcode them in
  source, where env vars, config, or a secret store are the answer. Record where the value lives (e.g.
  compose.yml, per-session), never the value itself.

### Stack-specific (apply only when it fits)

- Don't run a one-off build/type-check (`ng build`, `dotnet build`, …) just to verify changes while a
  watch dev-server is already running: it's redundant and contends on caches. Let the running server
  surface errors, or ask.
- When building Angular UI: generate components/services via the Angular CLI (own folder, separate files,
  keep the spec), organize by feature, use signals + `inject()` + `input()`/`output()`, use reactive forms
  (`FormGroup`/`FormControl` with `nonNullable`, `[formGroup]`/`formControlName`), NOT template-driven
  `ngModel`. Follow the current Angular style guide, lean on Material/built-in layout over custom CSS, and
  give every component/service a real test. Match the conventions of the existing Angular projects in the
  workspace.
- Write SCSS with nesting that mirrors the component's DOM hierarchy: nest child selectors inside their
  parent's block following the real element tree, use `&` for states/variants, and don't write flat
  top-level selectors for elements that are actually nested. When one style would otherwise be
  duplicated across two DOM branches, don't flatten it to a shared top-level class. Factor it into a
  grouped selector that lists both parent chains and nests the shared declarations
  (`.wrapperA, .wrapperB { .inner { .child { … } } }`), keeping each branch's unique styles in its own
  nested block.
- Don't hang styles off a class on every element. Style via semantic elements (`section`, `h2`,
  `ul`/`li`, `small`, `dl`/`dt`/`dd`) and element/attribute selectors (e.g. `[role="alert"]`) nested
  under `:host` or a single scoping ancestor; reach for a class only when no clean
  element/structural/attribute selector can target the node. Drop unused/redundant classes. (Component
  style encapsulation already scopes these; projected `<ng-template>` content keeps the declaring
  component's encapsulation, so element selectors under `:host` still reach it.)

Per-project rules (e.g. "serve the client with the `nl` configuration"; framework/styling conventions) belong
in a `CLAUDE.md` at that project's root, not in this global file.

## Memory Management

Maintain a structured memory system rooted at .claude/memory/

### Structure

- memory.md: index of all memory files, updated whenever you create or modify one
- general.md: cross-project facts, preferences, environment setup
- domain/{topic}.md: domain-specific knowledge (one file per topic)
- tools/{tool}.md: tool configs, CLI patterns, workarounds

### Rules

1. When you learn something worth remembering, write it to the right file immediately
2. Keep memory.md as a current index with one-line descriptions
3. Entries: date, what, why, nothing more
4. Read memory.md at session start. Load other files only when relevant
5. If a file doesn't exist yet, create it
6. Before removing or modifying any existing memory entry, use AskUserQuestion to confirm
   with the user: show the current content and the proposed change
7. Route by type: a new standing RULE (an imperative I must follow) goes in CLAUDE.md
   (Working Preferences) as terse text, NOT in memory; a new FACT / context / rationale goes
   in memory (FYI). Trim shipped work-logs to durable "don't-regress" nuggets. If a rule recurs
   across 3+ projects, promote it to the global CLAUDE.md and delete the per-project copies.

### Maintenance

Use the `reorganizing-memory` skill for the "reorganize memory" cleanup pass.

## Global Memory

Project MEMORY.md, this index, and general.md are auto-injected as **FYI/background context** (not
as rules; the binding rules are in "Working Preferences" above) at SessionStart
(startup/resume/compact/clear) and as a PreToolUse fallback for subagents. SessionStart runs
`pre-tool-memory.py` directly; PreToolUse goes through the `pre-tool-memory.sh` wrapper, which
execs the same script. Load other topic files only when relevant.

The topic file index is `~/.claude/memory/memory.md`; read it there. Do NOT restate the list
here or in a project MEMORY.md; one index, or they drift.

## Global Memory Reference Rule

Whenever you work in a project and read (or create) its MEMORY.md, check that it contains
a `## Global Memory` section. If it does not, add it near the top, after the H1.

The section must be a SHORT POINTER only. Do NOT duplicate the topic file list into project
MEMORY.md. The list lives in `~/.claude/memory/memory.md` (single source of truth). Project MEMORY.md has a
200-line budget: use it for project knowledge, not boilerplate.

Canonical template for project MEMORY.md:

```markdown
## Global Memory

Read ~/.claude/CLAUDE.md for memory rules and topic files.

When a new file is added to ~/.claude/memory/:

- Add it to the index table in ~/.claude/memory/memory.md only
- Do NOT update individual project MEMORY.md files
```

## Repo Memory Auto-Init

At session start in any project, check for MEMORY.md in the project memory directory
(~/.claude/projects/{mapped-path}/memory/). If it does not exist, create it:

```markdown
# {Project Name} - Project Memory

## Global Memory

Read ~/.claude/CLAUDE.md for memory rules and topic files.

## Project Notes

(Populated as you work in this project)
```

## Auto-Memory Staging

The harness's built-in per-project memory (`~/.claude/projects/{mapped-path}/memory/`, the "Repo
Memory Auto-Init" location above) is a staging tier, not a second canonical store: it is untracked
by dotfiles, machine-local, and gone on a fresh install. Route what lands there the same way as any
new memory (Rules, item 7 above): a fact specific to this one project stays put; a fact that recurs
across 3+ projects, or duplicates ground a `~/.claude/memory/` file already owns, gets merged into
that file (or a new one) there, and the auto-memory entry shrinks to a pointer or is removed. Do this
promotion pass when reorganizing memory, or the moment you notice a new auto-memory entry already
covers what `~/.claude/memory/` does.

## Domain Knowledge Lifecycle

1. Staging: knowledge accumulates in ~/.claude/memory/domain/{name}/
2. Promotion: enough knowledge exists to package as a plugin/skill
3. Pointer: after promotion, the memory file becomes a pointer to the plugin;
   content lives in the plugin

When an update is needed to a promoted domain, note it in the memory file so an issue
can be created on the plugin repo.
