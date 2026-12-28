---
name: writing-mails
description: Use when drafting, rewriting, replying to or sending an email on the user's behalf, or when asked to mail, email or let someone know something by mail (mailtje, mailen, beantwoorden).
user-invocable: true
argument-hint: "[recipient and what to say]"
---

> Apply the [house rules](../_shared/house-rules.md) first.

# Writing Mails

The mail must read as if the user typed it, and the user is the one who sends it. Claude writes the
body, gets a yes on the exact text, and puts it in the user's own mail client.

## 1. Read before writing

Before the first draft, not after being corrected:

- The mail being answered, in full.
- Three to five recent mails the user sent, to this recipient first, then to similar ones (colleague
  or client). Search Sent Items. Weigh short, everyday mails most: long structured ones may have
  been drafted by Claude.

What those mails show wins over the profile below. No mail connector: use the profile and say so.

## 2. Voice profile

| Aspect    | How the user writes                                                                          |
|-----------|----------------------------------------------------------------------------------------------|
| Greeting  | `Hi <first name>,` for colleagues and clients; `Allen,` for a group; none on a quick reply   |
| Opening   | The point itself, often `Ik heb ...`; no pleasantries, no announcing what the mail is about  |
| Length    | One to three short paragraphs; one or two sentences when that answers it                     |
| Sentences | Conversational, joined with `maar`, `dus` and commas; asides in brackets                     |
| Certainty | Says plainly what is not known: `als het goed is`, `uit het hoofd`, `ik weet het niet zeker` |
| Jargon    | English technical terms stay English: release, PR, migration, default value                  |
| Lists     | Only for real lists, such as the changes in a release                                        |
| Ending    | Stops after the last fact or question                                                        |

Write in the language of the thread. Never type a sign-off, name or signature: the mail client adds
the company signature, greeting line included.

Too formal, too complete:

> Hoi Sam, De configuratie van de testomgeving is afgerond. De volgende onderdelen zijn aangepast:
> (...) Mocht je nog vragen hebben, dan hoor ik het graag. Groet,

The user's voice:

> Hi Sam,
>
> Ik heb de testomgeving aangepast, dus inloggen zou nu weer moeten werken. De oude accounts heb ik
> nog laten staan (ik weet niet zeker of die nog gebruikt worden).

Cut whatever the recipient does not need in order to know or do something. Keep facts exact: never
claim the user did, checked or promised something that did not happen.

## 3. New recipient

No earlier mail to this person in Sent Items? Then also:

- **Address.** Use the one the user gave, or look the name up (`search_people` in the Microsoft 365
  connector, then senders and recipients in the mailbox). Never build an address from a name and a
  company pattern. No match, or more than one: ask.
- **Greeting.** Still `Hi <first name>,`. The user does not write `Geachte` or `Dear`. For a general
  mailbox or someone whose first name is unknown there is no example: ask.
- **Reason first.** Open with who pointed the user to them or what prompted the mail, then the
  question: `Ik had van Kim begrepen dat je ... wilde`.
- **Introduction.** Only for someone outside the company who cannot place the user: one short clause
  with what they work on. The signature already gives name, role and company.
- **Complete strangers and English.** No examples were found. Say so when showing the draft, and ask
  how formal it should be.

## 4. Approve

Show the recipient's full address, the subject and the full body, then ask. A changed text needs a new yes.

## 5. Hand over

The Microsoft 365 connector stamps mails and drafts it creates with an `X-AI-Generated` header, and
that cannot be switched off. Do not create the mail there unless the user picks that after hearing
about the header. The user's own client is the default:

**New mail (macOS, Outlook).** Opens a filled-in compose window; the user presses send.

```bash
python3 -c '
import subprocess, sys
from urllib.parse import quote
to, subject = sys.argv[1:3]
body = quote(sys.stdin.read().strip().replace("\n", "\r\n"))
url = f"mailto:{quote(to, safe=chr(64) + chr(44))}?subject={quote(subject)}&body={body}"
subprocess.run(["open", "-a", "Microsoft Outlook", url], check=True)
' "name@example.com" "Subject" <<'EOF_MAIL'
Hi Sam,

Body text.
EOF_MAIL
```

On Linux, replace the `open` call with `["xdg-open", url]`, which uses the default mail client.

**Reply.** `mailto:` cannot thread. Copy the body to the clipboard (`LC_ALL=en_US.UTF-8 pbcopy`, or
`wl-copy` / `xclip -selection clipboard` on Linux), read it back, and name the mail to reply to by
sender, date and subject.

Say that the mail is ready, not that it is sent. It is sent once the user says so or it shows up in
Sent Items.

## Common mistakes

| Mistake                                         | Instead                                               |
|-------------------------------------------------|-------------------------------------------------------|
| Drafting first, reading the user's mails later  | Step 1 comes first                                    |
| Typing `Groet` or a signature                   | End after the last sentence                           |
| Listing every detail that was handled           | Only what the recipient needs                         |
| Creating a connector draft "just to prepare it" | The draft carries the header too; use the mail client |
