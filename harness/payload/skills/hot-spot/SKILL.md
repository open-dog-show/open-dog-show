---
name: hot-spot
description: Resolves one Hot spot ticket in a fresh session. The agent reads the ticket and the storm branch's model, grills the one question with a recommended answer first, and posts the decided answer on the ticket for the storm session to apply. Use when a Hot spot ticket a Design storm or a Big Picture storm deferred is ready to answer.
argument-hint: <hot-spot-ticket-number>
disable-model-invocation: true
license: MIT
---

# Hot spot

A storm deferred one Hot spot to this ticket because it could not be answered in the storm: the person who must answer was not there, the answer needed a fact from outside the storm's material, or it asks where the context's edge runs. You resolve that one question with the human, one decision at a time, and post the answer on the ticket. The storm session applies it to the model the next time it starts a batch; you never touch the model.

## Never

- **Never commit to the storm branch, and never edit `context-model/`.** The storm session is the branch's only writer. Your answer lives on the ticket.
- **Never read the storm's transcript.** You start from the ticket and the pushed branch alone.
- **Never answer for a stakeholder.** When `answer_by` names a stakeholder, the answer is theirs: on the ticket in their own comment, or recorded there by the human, who names them.
- **Never write `CONTEXT.md` or `CONTEXT-MAP.md` other than through `/domain-modeling`.**

## Starting

1. Run `echo "${HARNESS_ASSIGNMENT:-none}"`. If it prints anything but `hot-spot-session`, the launcher did not open this session on its assignment: tell the human once that it is off its assignment, and carry on.
2. Read the ticket: `gh issue view <n> --comments`. Its body holds the Hot spot's fields, the storm branch and the file to read there. A comment may already hold a stakeholder's answer.
3. Read the Hot spot where the storm left it, from the pushed branch and never from a checkout of it:

   ```bash
   git fetch origin <storm-branch>
   git show origin/<storm-branch>:<context-file>
   ```

   Read the Slices its `about` names the same way: each sits beside `context.yml` under `context-model/slices/`, named by its element in kebab case. Read the context's `CONTEXT.md` on main for its words.
4. If the entry is no longer in `context.yml`, the storm resolved it meanwhile: tell the human, and stop.

## Grilling the question

Put the Hot spot to the human as one question, in the grilling idiom:

1. your recommended answer first, grounded in the ticket, the model and `CONTEXT.md`, with the line it rests on;
2. then the alternatives;
3. "Reject the Hot spot" last, for a question that turns out not to need an answer.

When the answer splits into decisions, ask them one at a time, each with its recommendation first. Say what each answer would change on the board: an element, a field, a Rule or a Slice, by its name.

When `answer_by` names a stakeholder who is not in the session, the human brings their answer. Ask whether they have it. If they do not, leave the ticket open and stop: the storm carries on without it, and its close waits.

## Posting the answer

The storm session reads the ticket's **last comment** as the answer, so post it as one comment and close the ticket with no comment after it:

```text
**Answer:** <the decided answer, in the domain's words>

**Changes on the board:** <each element, field, Rule or Slice it changes, by name, and how>

**Answered by:** <the human, or the stakeholder role, as the human recorded it>
```

```bash
gh issue comment <n> --body-file <file>
gh issue close <n> --reason completed
```

A rejected Hot spot is closed as not planned, its reason the ticket's last comment: `gh issue close <n> --reason "not planned" --comment "<why it needs no answer>"`. The storm session deletes the entry with that reason.

## A Hot spot on a Big Picture board

When the ticket's body names `big-picture-board.yml` as the file to read, a Big Picture storm deferred it. Read the entry from that file on the pushed branch, as above, and the events its `about` names there. Its answer, a boundary question too, goes on this ticket alone: the storm's own pull request carries the map, so open none.

## A boundary Hot spot

When `boundary` is `true` on a Design storm's Hot spot, the answer moves one event or capability between contexts that exist, and the context map is where it is written:

1. Decide the answer as above.
2. On a branch of its own from `origin/main`, `hot-spot/<n>-<the Hot spot's name>`, run `/domain-modeling` on `CONTEXT-MAP.md`, and open its pull request to main with `Closes #<n>` in the body.
3. Post the answer comment, naming the pull request. Leave the ticket open: the merge closes it, and the storm session then takes main and resolves the Hot spot.

The storm deferred it because no answer would change the set of contexts. If the human now finds that one would, splitting one, merging two, adding one or retiring one, it is no Hot spot ticket's to settle: post that as the answer, naming the contexts it would change, and close the ticket as completed. The storm session, applying it, pauses for a Big Picture storm.

## Commits

End every commit you make in this session with a `Deviations:` trailer, the message's last paragraph: `Deviations: none`, or one `Deviations:` line per instruction you did not follow as written, giving the instruction, quoted; what you did instead; and why: the instruction was wrong, an input was missing, two instructions contradicted, a tool was absent, or you did not follow it and noticed afterwards.
