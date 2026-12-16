---
name: planning-sprints
description: Use when planning one or more sprints ahead on a GitHub Projects board, estimating team capacity or velocity from past sprints, putting backlog issues into sprint iterations, adding new sprint iterations, or setting issue start and target dates for a sprint.
user-invocable: true
argument-hint: "[number of sprints]"
allowed-tools:
  - Bash
  - Read
  - Write
---

> Apply the [house rules](../_shared/house-rules.md) first.

# Planning Sprints

Plan from measured throughput, per person, in the board's priority order; draft the plan in one
file, apply it only after approval, then read the board back. Board specifics (org, project
number, field names, priority order, team) live in project memory, never in this skill.

## Capacity

| Step               | Rule                                                                                                                                                                                                                                     |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Window             | Only sprints that match today's team and availability. Drop sprints before a join, onboarding sprints, and sprints where someone worked different days.                                                                                  |
| Output per person  | Done **plus Review** points per sprint, averaged over the window. Review is finished development waiting on a reviewer.                                                                                                                  |
| Count once         | Each item counts in the sprint it was developed in. If a Review item is later moved into the next sprint to be merged, it shows there but is not counted as that sprint's development output again. Say which convention the board uses. |
| Load factor        | Plan at about 75% of the raw total (bugs, review rework, interruptions). State the number used.                                                                                                                                          |
| Holidays and leave | Prorate per sprint by working days lost. A holiday spanning a sprint boundary cuts **both** sprints.                                                                                                                                     |
| Specialist lane    | Work only one person can do is capped by that person's own capacity, whatever the team total says.                                                                                                                                       |

Never plan from Done alone: it measures review throughput, not development, and undercounts a
team whose review queue is the bottleneck. Never use the team total for specialist work.

## Placing issues

1. Only refined issues (acceptance criteria, sized, status Todo or further) go in a sprint. An
   unrefined issue gets refined first or stays out.
2. Fill in the board's priority order. Skip an issue only when its lane is full, and say so.
3. Items already In Progress or Review go in the sprint where they will be finished (the next
   one when planning starts at a sprint boundary), so the sprint view shows them; they do not
   consume new development capacity.
4. Leave headroom in the last planned sprint for incoming bugs.
5. List what did not fit, with the reason (usually a specialist lane), and the options: split
   it, pair someone, add capacity, or accept a later sprint. A critical item that does not fit is
   the first thing to tell the user.

## Draft, approve, apply

Write the plan to the session `specs/` folder (`kind: plan`, `status: draft`): capacity with its
inputs, per sprint the issues with Size, assignee lane and points, what did not fit, and the
exact board changes. Give the absolute path and wait. Only the user sets it approved.

Setting Sprint, Size and dates changes board fields, not the issue body: it is not an issue edit
and does not send an issue back to To Be Refined.

## Board mechanics

| Task                     | How                                                                                                                                                                                                                                                                                                                            |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Add iterations           | `updateProjectV2Field` with `iterationConfiguration` **replaces the whole list**: send every existing iteration with its `id`, `startDate`, `duration` and `title`, plus the new ones. An existing iteration sent without its `id` is recreated and its assignments are lost. Save the field's current config to a file first. |
| Set Sprint, Size, Status | `gh project item-edit --project-id <id> --id <item> --field-id <field> --iteration-id / --number / --single-select-option-id`                                                                                                                                                                                                  |
| Start and Target date    | If they are organization issue fields, `item-edit` fails: use the `setIssueFieldValue` mutation (`issueId`, `issueFields: [{fieldId, dateValue}]`, clear with `{fieldId, delete: true}`). Convention: the sprint's first and last day.                                                                                         |
| Pagination               | `gh api graphql --paginate` needs the cursor variable named `$endCursor`.                                                                                                                                                                                                                                                      |

## Verify

Run `check-sprints.py` (in this folder) after every apply:

```bash
python3 ~/.claude/skills/planning-sprints/check-sprints.py --org <org> --project <n> --sprint "Sprint 15" --sprint "Sprint 16"
```

It prints points and statuses per sprint and every violation: To Be Refined, no Size, or a
missing or wrong Start/Target date. Exit code 1 means violations. Quote its output to the user.

## Common mistakes

| Mistake                                                    | Fix                                                     |
| ---------------------------------------------------------- | ------------------------------------------------------- |
| Averaging every past sprint                                | Use only the window that matches today's team           |
| "Counting Review double counts"                            | Count each item once, in the sprint it was developed in |
| Planning at 100% of the average                            | Apply the load factor                                   |
| Halving only the sprint named after the holiday            | Prorate every sprint the holiday touches                |
| Refusing the iteration mutation, or sending it without ids | Send the full list with ids, after saving a backup      |
| Treating a Sprint or date change as an issue edit          | Field changes keep the status                           |
| Sprinting an issue that only has a size                    | A size is not refinement                                |
