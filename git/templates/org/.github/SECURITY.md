# Security policy

## Reporting a vulnerability

Report a vulnerability, an exposed secret or another security weakness with the **Security**
issue form in the affected repository. The form asks for the location, severity, who can trigger
it, the impact and whether credentials need rotating.

- **Never paste secrets, tokens, passwords or working exploit payloads into an issue.** Issues
  keep their edit history, so removing a value later does not remove it. Say where a secret lives
  (file, setting, vault) instead of what it is.
- Describe how the weakness can be reached, not a ready-to-run attack.
- If a credential is exposed, say so in the form. Rotate it as soon as possible; deleting it from
  the code does not remove it from the history.

The Security form is only available to people with access to the repository. If you have no
access, contact the person or company you work with directly.

## Handling

Security issues are triaged before other work. Triage sets the matching `severity:*` label, and a
fix comes with a regression test that keeps the weakness closed.
