---
name: booking-toggl-time-in-timewax
description: Use when booking, logging or syncing time from Toggl into Timewax, filling a Timewax timesheet (urenstaat) after the fact, or setting up Toggl projects so they match Timewax projects and activities.
user-invocable: true
argument-hint: "[YYYY-MM-DD | setup]"
---

> Apply the [house rules](../_shared/house-rules.md) first.

# Booking Toggl Time in Timewax

Read Toggl through the Toggl MCP server (`mcp__toggl__*`, `https://app.toggl.com/mcp`); no tools
means it is not added or not signed in: the user runs `/mcp`. Drive Timewax in a browser
(Playwright MCP) while the user is logged in; the user signs in themselves (Timewax often uses
Microsoft SSO), you never handle credentials. Every write to Timewax is booked under the user's
name and its description is customer facing, so nothing is saved before the user approves a
preview.

Per-user facts (which lines they book, what is not bookable for them, their Toggl workspace) belong
in the project memory of the session, not in this skill. Read it first and add what you learn.

## Quick reference

| Need                         | Where                                                                                        |
|------------------------------|----------------------------------------------------------------------------------------------|
| Toggl entries of a day       | `query_time_data`, `period` from = to = the day: local `start`/`stop`, `project_name`, id    |
| Toggl projects (id, name)    | `dictionary.projects` of a `query_time_data` result; only projects with time in its period   |
| Move an entry to a project   | `time_entries_update` with `time_entry_id` and `project_id`; it writes at once               |
| Toggl Track sync             | `imports_track_sync_get`; mode `disabled` means time tracked in Track never arrives          |
| Timewax timesheet            | `apps.timewax.com/timesheets/`; legacy ExtJS app inside `iframe#legacy-page-iframe`          |
| Week list and status         | ExtJS `tim-period-grid` store: `week`, `weekSub`, `totalHours`, `status` (approved = locked) |
| Lines of the open week       | `tim-time-grid` store: `projectCode`, `projectName`, `activityName`, `weekDay1..7`           |
| A booked entry               | `weekDayN`: `startTime`, `endTime`, `typeId`, `reference`, `description`, `timelineId`       |
| Every line the user can book | "Favorieten" link under the timesheet; read its grid store, close with "Annuleren"           |
| Planned work                 | Agenda, view "Mijn agenda"; mirrored to Outlook as "Timewax boeking" events                  |

## Setup: Toggl projects that match Timewax

1. List the lines on the user's current timesheet and the bookable lines from "Favorieten".
2. Propose one Toggl project per Timewax project + activity, named
   `<projectCode> <projectName> · <activityName>`, under a Toggl client named after the Timewax client.
3. Let the user drop lines they never time (leave, sick). The MCP server has no project tools, so
   the user creates the agreed projects in Toggl.
4. Moving old entries onto the new projects: back up every entry's `project_id` first, then match by
   evidence (below) and move each with `time_entries_update` after a yes. A project without time
   yet is not visible through the MCP: ask the user for its id. Archive old projects only when asked.

Do not derive the list from past weeks' totals: project managers move booked hours to other lines
for billing, so history shows how hours were billed, not where they were booked.

## Booking a day

1. Toggl entries for the local day (`query_time_data`); no date given means today. None at all?
   Check the Track sync before concluding nothing was tracked. Skip running entries. Round each
   duration UP to the next 15 minutes; exact quarters stay as they are.
2. Map each entry's Toggl project to its Timewax line. Unclear? Gather evidence, then ask. An entry
   for a support ticket: first look in "Favorieten" for a line whose `activityCode` is the ticket
   number (a ticketing sync creates one per ticket on the client's call project) and book there.
   No such line: use the user's fallback line from memory, or ask.
3. Open the week in Timewax. An approved week cannot take new lines: report it, do not force it.
   Compare with lines already booked that day so nothing is booked twice.
4. Write the Omschrijving for the client who reads the invoice: a full sentence in the language of
   the user's earlier remarks, never the terse Toggl text. Fill Referentie when an issue is known
   (for example `<Client> issue ID 250`); GitHub issues the user touched that day are a good source.
5. Pick the Type (work location) per entry: the user's usual one from memory, unless the day says
   otherwise (an on-site meeting); unsure, ask.
6. Show a preview: time, line, Type, Omschrijving, Referentie, actual and booked hours, total. Wait
   for a yes.
7. Book each entry, then reload the timesheet and read the week back from the store, Type
   included. Never press "Indienen" (submit); that stays with the user.

## Timewax booking mechanics

- Open a week by clicking its row's "Open" cell in the week list; selecting the row another way
  leaves the lines grid empty.
- The week list holds one year. For an earlier year, go back to the list ("Terug naar lijst") and
  set the hidden years combobox (`reference: 'years'`) with `setValue(<year>)`; the "<" button
  stops at week 1. The list renders rows lazily, so call `ensureVisible(record)` before looking for
  a row's "Open" cell.
- The lines grid is split into a locked and a normal view, so a cell's position in its row is not
  its column index. Find a day cell by its column (`td.x-grid-cell-<column.id>`) and check the
  dialog's Datum before filling anything.
- Click the day cell of the line: an inline hours field opens. Click its pencil icon
  (`[id$="-trigger-edit"]`) to open the "Details" dialog.
- Fill Tijd start, Tab, Tijd end, Tab (hours compute themselves), Type, Referentie, Omschrijving.
- Type (`lookupReference('typeField')`) starts empty on a new entry. Saving works without it, but
  submitting the week then fails with "Kan geen urenregels indienen zonder type".
- Read the dialog's field values through ExtJS before clicking "Opslaan".
- A second entry on the same line and day: row menu (≡), "Extra regel", then use the new row.
- Wait for the save to finish before reloading or navigating.

## Evidence when an entry is ambiguous

- Timewax lines of the same day that overlap the entry's start and end time.
- The Timewax agenda and the Outlook "Timewax boeking" events for that day.
- Meetings in the user's calendar; GitHub issues, PRs and commits from that time.

Still unclear: ask the user. Never guess a billable line.

## Common mistakes

| Mistake                                         | Fix                                                              |
|-------------------------------------------------|------------------------------------------------------------------|
| A stray click opened a "Details" dialog         | Close it with "Annuleren" and confirm nothing was saved          |
| Assuming a line from past weeks is bookable     | Check the "Favorieten" list; managers book on lines users cannot |
| Copying the Toggl description into Omschrijving | Rewrite it for the client; it appears on the invoice             |
| Booking a ticket on a general project line      | Look for the ticket's own line in "Favorieten" first             |
| Leaving Type empty                              | Set it on every entry; the read-back checks `typeId`             |
| Reloading right after "Opslaan"                 | Wait for the save, then reload and read back                     |
| Booking into an approved week                   | Report it to the user instead                                    |
| Submitting the week                             | Never; the user submits                                          |
