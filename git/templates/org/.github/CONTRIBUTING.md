# Contributing

How work moves from an idea to a merged change in this organization's repositories. A repository
can add its own `CONTRIBUTING.md` for project specifics; this one applies wherever it has none.

## Start from an issue

1. Open an issue with one of the issue forms. Pick the form that matches the work: bug, feature,
   chore, tech debt, security or question. The form adds it to the backlog.
2. Agree on the scope in the issue before writing code. Trivial fixes may skip this step.
3. Assign yourself and move the issue to In Progress when you start, not before.
4. Create the branch from the issue (Development, Create a branch, or `gh issue develop <number>
   --checkout`) and keep GitHub's default branch name, so the branch and pull request link back
   to the issue.

## Commits

- One logical change per commit. Several small commits beat one large mixed one.
- Write the subject in the imperative ("Add login throttling"), and keep it short.
- Don't bundle refactors or formatting of code you did not otherwise touch.
- Never commit secrets, credentials or customer data. Commit where a value lives (a setting, a
  vault entry), never the value itself.

## Pull requests

- Fill in every section of the pull request template: Why, How, Testing and Links.
- Keep a pull request to one issue. Split unrelated changes into their own pull request.
- Every check must pass: formatting, linting, tests and build.
- At least one other developer reviews before merging.

## Reuse before you write

No duplicated code, test code included. Before writing a function or helper, search the repository
for one that already does the job, by what it does rather than by its name, and check the standard
library and the existing dependencies too. When something is needed a second time, move it to where
the repository keeps shared code and import it from both places; never copy it.

## Tests

Add or update tests with every change in behaviour. Cover the happy path, edge and boundary cases,
and what must not work: rejected input, denied access and injection attempts. A bug fix comes with
a regression test that keeps the bug fixed.

## Documentation

Update the repository's documentation in the same pull request as the change it describes:
setup, commands, configuration, API contracts, data model, architecture or deployment. Removing
something removes its documentation too. Describe what the code does, not what it is meant to do.

## Security

Never report a vulnerability in a public place. See [SECURITY.md](SECURITY.md).
