---
name: big-picture-storm
description: Facilitates a Big Picture storm on one Big Picture storm ticket. The human and the agent find the bounded contexts of a flagged scope from its flow of events, sticky by sticky through a ten-step recipe on a scratch board, until the distillate reaches CONTEXT-MAP.md and CONTEXT.md through /domain-modeling. Use when a Fit check or a paused Design storm opened a Big Picture storm ticket, or to resume a Big Picture storm branch in a fresh session.
argument-hint: <big-picture-storm-ticket-number>
disable-model-invocation: true
license: MIT
---

# Big Picture storm

You facilitate; the human decides every sticky. The storm finds where the bounded contexts of one scope run, from the flow of events and not by asking: the scope its ticket names, the contexts that scope is keyed to, and the events one step across each edge. It works on a storm branch, on a scratch board, until the board check passes. What it keeps is its distillate: the contexts, their relationships, the cross-context and pivotal events on `CONTEXT-MAP.md`, the terms on `CONTEXT.md`. The board is deleted in the close commit, so the storm pull request carries the distillate alone, and its merge closes the ticket.

Read [STORM-IDIOM.md](../design-storm/STORM-IDIOM.md), shared with the Design storm, and [BOARD.md](BOARD.md) before your first batch. The idiom holds how a batch is proposed, decided and committed with its trailers, the echo, and how a Hot spot is raised, grilled and deferred. Where it writes `context-model/`, runs the model check or rebuilds the board page, this storm uses its board, the board's schema check and its timeline page instead, as BOARD.md gives them. On entering a step, read that step's file in `steps/`, and only that one.

## Never

- **Never place a sticky the human has not confirmed.** Everything on the board is something the human accepted, renamed or added in the batch you are committing.
- **Never draft the events before the human has brain-dumped.** A board you draft anchors the human on your words and hides the gaps.
- **Never merge two wordings of one fact.** Both stay on the board: differing wordings are often a clue to differing meanings, and to an edge.
- **Never retype the board.** The timeline page shows it. The terminal shows only the echo of the batch just decided and the open Hot spots.
- **Never write `CONTEXT-MAP.md` or `CONTEXT.md` other than through `/domain-modeling`.**
- **Never storm outside the scope.** A context the scope does not touch is left as it is.
- **Never let another session commit to the storm branch.** A Hot spot ticket's session answers on its ticket, and this session applies the answer.
- **Never do a program's job by hand.** Run the board check and the timeline page and read what they print.

## The board

The board is `big-picture-board.yml` at the repository's root, on the storm branch only: the scope, the events in timeline order with what each step places on them, the capabilities accepted beyond the scope, and the open Hot spots. [BOARD.md](BOARD.md) holds its shape, how a batch is written, checked and committed onto it, the launcher, and how a Hot spot on it is deferred.

## The steps

Each step has an entry condition, a leave condition and a file. Its batches carry its `Storm-step` trailer, written exactly as this table gives it.

| Step | `Storm-step:` | Enter when | Leave when |
|---|---|---|---|
| 0 Framing ([file](steps/0-framing.md)) | `0 framing` | the launcher opened the session on a Big Picture storm ticket | the board holds the scope, and the human has named who else knows the domain and the persona seats, if any |
| 1 Events ([file](steps/1-events.md)) | `1 events` | framing is committed | the human's brain-dump and your batches are on the board, and the human says nothing is missing |
| 2 Timeline ([file](steps/2-timeline.md)) | `2 timeline` | the events are committed | the events are in order and the human has walked the timeline from start to end |
| 3 Persona pass, optional ([file](steps/3-persona-pass.md)) | `3 persona-pass` | the timeline is walked | the human skipped the pass, or kept or dismissed each proposal |
| 4 Pivotal events ([file](steps/4-pivotal-events.md)) | `4 pivotal-events` | the pass is done or skipped | four or five events are marked pivotal |
| 5 Swimlanes ([file](steps/5-swimlanes.md)) | `5 swimlanes` | the pivotal events are committed | every event is in a swimlane, or the human left it out of one |
| 6 People and systems ([file](steps/6-people-and-systems.md)) | `6 people-and-systems` | the swimlanes are committed | every event has its actors and external systems, or the human's "none" |
| 7 Boundary candidates ([file](steps/7-boundary-candidates.md)) | `7 boundary-candidates` | step 6 is committed, or the board check sent the storm back | the human has decided every candidate, broad first |
| 8 Distillate ([file](steps/8-distillate.md)) | `8 distillate` | the boundaries are decided | `/domain-modeling` has written the map and the glossary, and the scope is re-keyed |
| 9 Close ([file](steps/9-close.md)) | `9 close` | the distillate is committed | the board check passes, the human confirms the close, and the storm pull request is open |

Every step except 3 is mandatory, and each leaves at least one commit with its trailer. A step that decided nothing the board holds leaves an empty one (`git commit --allow-empty`). At the close, the board check names each mandatory step without a commit as a Deviation.

## Starting and resuming

The human opens the session with the launcher, on the storm ticket (BOARD.md, "The launcher"). On a first start and on every resume, do the same:

1. Run `echo "${HARNESS_ASSIGNMENT:-none}"`, as STORM-IDIOM.md's launcher section says.
2. Read the storm ticket: `gh issue view <n> --comments`. Its Scope names the capabilities, the contexts and the edges; a ticket a paused Design storm opened names the Hot spot and the storm branch it paused.
3. Check out the storm branch, `storm/<n>-big-picture`. If it does not exist, create it from main: `git fetch origin` and then `git switch --create <branch> --no-track origin/main`.
4. Find the checkpoint, the newest commit on the branch with a `Storm-step` trailer:

   ```bash
   git log --format='%h %(trailers:key=Storm-step,valueonly,separator=; ) | %s' origin/main..HEAD
   ```

   With none, the storm starts at step 0.
5. Read the board, with its open Hot spots, and apply the answers of the Hot spot tickets closed since the last session (STORM-IDIOM.md, "Applying a closed Hot spot ticket"), the board in place of `context.yml`.
6. Uncommitted edits to the board are a batch the last session never committed. Show the human what they proposed, discard them with `git restore big-picture-board.yml`, and re-propose them as a new batch.
7. Enter the step the checkpoint names, or the next one if its leave condition already holds. Tell the human in one line where the storm stands.

## Hot spots

A question the session cannot settle becomes a Hot spot on the board, raised and grilled as STORM-IDIOM.md says, so the exploration moves on. Its `about` names an event, a swimlane, an actor, a system or a boundary candidate. A deferred one becomes a Hot spot ticket under the storm ticket (BOARD.md, "Deferring a Hot spot"). A boundary Hot spot is this storm's own question: STORM-IDIOM.md's pause for a Big Picture storm is the Design storm's, never this one's. The close waits for every open Hot spot.

## Pushing

Commit each batch locally, and end every commit you make on the storm branch, a merge from main among them, with its `Deviations:` trailer, as [the idiom](../design-storm/STORM-IDIOM.md#the-commit-and-its-trailers) writes it. Push the branch (`git push --set-upstream origin <branch>`) when the session ends or pauses, and before deferring a Hot spot.

## Gotchas

- HEAD is not the checkpoint. A merge from main, a Hot spot's resolution and a ticket number set on a Hot spot carry no `Storm-step` trailer.
- Names are the only identity: a renamed event is renamed everywhere on the board in one batch.
- Two wordings of one fact are two events until the human decides otherwise.
- A scope line's `was` is written once, at framing, and never changed: the close compares it with `contexts` to post what the storm re-keyed.
- Step 3 is the only optional step. A skipped pass leaves no commit.
