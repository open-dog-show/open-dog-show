---
name: design-storm
description: Facilitates a Design storm on one Feature ticket. The human and the agent build one bounded context's Context model sticky by sticky through an eleven-step recipe, each decided batch committed on the storm branch, until the board closes into a Spec the human signs. Use when a Feature ticket is ready to storm, to resume a storm branch in a fresh session, or to reopen a signed storm on a Slice the Translation returned.
argument-hint: <feature-ticket-number> [<the Translation's return line>]
disable-model-invocation: true
license: MIT
---

# Design storm

You facilitate; the human decides every sticky. The storm extends one bounded context's Context model, `context-model/` at the context's home, for the one feature its Feature ticket names. It works on a storm branch until the board is complete, every Hot spot is answered and the model check passes in strict mode. Merging the storm pull request signs the Spec.

Read [STORM-IDIOM.md](STORM-IDIOM.md) before your first batch. It holds how a batch is proposed, decided, written, checked, committed and echoed; how a Hot spot is raised, grilled, deferred and applied; and the commands for the launcher, the model check and the board view. On entering a step, read that step's file in `steps/`, and only that one.

## Never

- **Never place a sticky the human has not confirmed.** Everything you write into `context-model/` is something the human accepted, renamed or added in the batch you are committing. Until they answer, a proposal is a question.
- **Never retype the board.** The board view shows it. The terminal shows only the echo of the batch just decided and the open Hot spots.
- **Never write `CONTEXT.md` other than through `/domain-modeling`.**
- **Never write a capability outside the Feature ticket's scope into the model.** Propose it to the human. An accepted one goes to the Effort ticket as a proposed Feature entry, or becomes a new standalone Feature ticket where there is no Effort ticket.
- **Never let another session commit to the storm branch.** This session is its only writer. A Hot spot ticket's session answers on its ticket, and this session applies the answer.
- **Never do a program's job by hand.** Build no board page, judge no check in your head, write no Spec: run the command and read what it prints.

## The steps

Each step has an entry condition, a leave condition and a file. Its batches carry its `Storm-step` trailer, written exactly as this table gives it.

| Step | `Storm-step:` | Enter when | Leave when |
|---|---|---|---|
| 0 Framing ([file](steps/0-framing.md)) | `0 framing` | the launcher opened the session on a Feature ticket, or a storm paused for a Big Picture storm resumes | Why, Who, Where and Bound by hold what the storm needs, and Where and the neighbouring events are confirmed against the context map |
| 1 Assumed and Still to check ([file](steps/1-assumed-and-still-to-check.md)) | `1 assumed-and-still-to-check` | framing is committed | every line of both sections is confirmed or is a Hot spot |
| 2 Events on one path ([file](steps/2-events.md)) | `2 events` | step 1 is committed | one path of events reaches the outcome the Why names, each branch parked as a `branch` Hot spot |
| 3 Sources of events ([file](steps/3-sources.md)) | `3 sources` | the path is committed | every event on the path has its source: a command and its actor, an external system, the clock or a policy |
| 4 Read models ([file](steps/4-read-models.md)) | `4 read-models` | every source is committed | every decision an actor or a policy takes has the read model it looks at, or the human's "none" |
| 5 Discover Aggregates ([file](steps/5-aggregates.md)) | `5 aggregates` | the read models are committed | `ungrouped` is empty; every aggregate has its responsibility, invariants, data, lifecycle answer and name; the domain services and the fulfillers are asked |
| 6 Branches ([file](steps/6-branches.md)) | `6 branches` | step 5 is committed | no `branch` Hot spot is open |
| 7 Are we over? ([file](steps/7-are-we-over.md)) | `7 are-we-over` | no branch is parked | the human declares the board complete |
| 8 Persona pass, optional ([file](steps/8-persona-pass.md)) | `8 persona-pass` | the board is complete | the human skipped the pass, or kept or dismissed each proposal |
| 9 Write-up ([file](steps/9-write-up.md)) | `9 write-up` | the board is complete and the pass is done or skipped | every Slice of the feature has its stories, Rules and Scenarios, and the context-level batches are decided |
| 10 Close ([file](steps/10-close.md)) | `10 close` | the write-up is done | the strict model check passes, the human confirms the close, and the storm pull request is open |

Every step except 8 is mandatory, and each leaves at least one commit with its trailer. A step that decided nothing a file holds leaves an empty one (`git commit --allow-empty`). At the close, the strict model check names each mandatory step without a commit as a Deviation.

## Starting and resuming

The human opens the session with the launcher (STORM-IDIOM.md, "The launcher"). On a first start and on every resume, do the same:

1. Read the Feature ticket: `gh issue view <n> --comments`.
2. Check out the storm branch, `storm/<n>-<feature-in-kebab-case>`. If it does not exist, create it from main: `git fetch origin` and then `git switch --create <branch> --no-track origin/main`.
3. Find the checkpoint: the newest commit on the branch that carries a `Storm-step` trailer. A merge from main does not hide it:

   ```bash
   git log --format='%h %(trailers:key=Storm-step,valueonly,separator=; ) | %s' origin/main..HEAD
   ```

   With no such commit, the storm starts at step 0, unless the Feature ticket is labelled `signed`: its storm has merged, and it reopens only on a Slice the Translation returned (below). With no return line among the arguments, tell the human that the Spec is signed and a signed storm reopens only on the Translation's return line, and end the session.
4. Read `context-model/`, with the open Hot spots in `context.yml`.
5. Apply the answers of the Hot spot tickets closed since the last session (STORM-IDIOM.md, "Applying a closed Hot spot ticket").
6. Uncommitted edits under `context-model/` are a batch the last session never committed, and its decisions went with that session. Show the human what the edits proposed, discard them with `git restore context-model/` and, for files the edits added, `git clean --force -- context-model/`, then re-propose them as a new batch.
7. Enter the step the checkpoint names. If its leave condition already holds, enter the next step. Tell the human in one line where the storm stands.

## Reopening on a returned Slice

The Translation stops for a Slice whose Context model leaves a question no Hole can answer, and returns the Slice to its Storm. Its `translation:` line names the Slice, or the Slices, and the question:

```text
translation: Slice 'Room availability' returns to its Storm: read-model field 'bookedDays' has no source in an event its Scenarios give
```

The human opens the reopened storm with the launcher, the line quoted whole as its last argument (STORM-IDIOM.md, "The launcher").

On a signed Feature ticket whose storm branch has no `Storm-step` commit since main:

1. Start the branch afresh from main. The old branch's commits are all on main already, so the push fast-forwards it: `git fetch origin` and then `git switch --force-create <branch> --no-track origin/main`.
2. Read the Slice names and the question from the line: each name in quotes after `Slice` or `Slices`, and the question after the colon that follows `returns to its Storm` or `return to their Storm`, past any `over <Hole>`. Check that each named Slice has its file in `context-model/slices/`. If one has none, the line is not this context's: tell the human and end the session.
3. Write the Hot spot entry. Its `question` is the Translation's words, as the line gives them; its `kind` is `unsure`, `about` the Slice names, `raised_by` `translation`, `basis` `given` with the whole line as `basis_detail`, `why` that the Translation holds the Slice back until the storm closes again, and `answer_by` the human. The human handed the line over, so the entry needs no batch of its own: write it, run the draft model check, and commit it alone with these trailers:

   ```text
   Storm-step: 9 write-up
   Storm-reopened: 9 write-up
   Deviations: none
   ```

   Echo it and rebuild the board as for any batch.
4. Grill the Hot spot (STORM-IDIOM.md, "Raising and grilling"). Its answer is the amendment.
5. Enter step 9, which owns a Slice's stories, Rules and Scenarios, and hold its leave condition for the returned Slices alone. Ask the context-level batches only for what the amendment touches. A batch that changes an element an earlier step decided, such as a read model's fields (step 4) or an event's fields (step 5), carries that step's trailer, as a gap at the close does. The batch that writes the answer deletes the entry, with its `Hot-spot-resolved:` trailer.
6. Close the storm at step 10. The steps before 9 are not rerun, and the missing-step check owes only the steps from the one `Storm-reopened` names. The Spec spans every storm of the Feature, so it keeps each Slice the first storm signed that the model still holds. The close writes it into the storm pull request only: the Feature ticket keeps its signed Spec until the merge. Merging the pull request signs the Spec again, and the Translation can then be run again past the returned Slice.

A reopened storm resumes as any storm does, with one difference: a checkpoint that names a step before the one its `Storm-reopened` trailer names is a batch the write-up made on an earlier step's element, so resume at the step `Storm-reopened` names.

A return line handed over again on a resume is the same return when the branch already records its Hot spot, open in `context.yml` or resolved in a `Hot-spot-resolved:` trailer: resume, and record no second Hot spot. A line that names another Slice or another question is a second return to the same reopened storm: check its Slices and write its Hot spot as in steps 2 and 3, commit it alone with the same three trailers, and grill it before the close.

## Pushing

Commit each batch locally, and end every commit you make on the storm branch, a merge from main among them, with its `Deviations:` trailer, as [the idiom](STORM-IDIOM.md#the-commit-and-its-trailers) writes it. Push the branch (`git push --set-upstream origin <branch>`) when the session ends or pauses, and before deferring a Hot spot to a ticket, so that the ticket's session and the board view can read it. Push no more often than that: each push runs the target's whole CI for a change to YAML files.

## Gotchas

- HEAD is not the checkpoint. A merge from main, a Hot spot's resolution and a ticket number set on a Hot spot carry no `Storm-step` trailer.
- A batch whose files the draft model check cannot read is never committed. Fix what the batch wrote, and re-ask the human where the fix changes a sticky. The gaps the draft check lists are expected mid-storm.
- Commands and events wait in `context.yml`'s `ungrouped` lists until step 5 places them under an aggregate.
- Names are the only identity. A rename is one batch that changes the name everywhere: in each list that holds it, in its Slice file's name and in every Scenario.
- A policy issues exactly one command (step 3).
- A Slice's file is its element's name in kebab case: `context-model/slices/book-room.yml` for the command `Book room`.
- Step 8 is the only optional step. A skipped pass leaves no commit.
