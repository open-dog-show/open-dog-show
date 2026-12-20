---
name: journeys
description: Works a Journeys ticket, or a standalone Feature ticket's journeys. For each persona the agent drafts that persona's journeys across the features from that persona's seat, the human accepts, edits or rejects each, the accepted ones are committed to journeys/ and named on the Feature tickets they cross, and the last decision is the effort's Walking skeleton. Use when the Feature cut's Journeys ticket is ready, or a one-session Feature ticket enters a journey before its Spec is signed.
argument-hint: <journeys-ticket-or-feature-ticket-number>
disable-model-invocation: true
license: MIT
---

# Journeys

A journey is one user's path through the product, across as many features and bounded contexts as the path needs. You draft the journeys, one persona at a time and from that persona's seat. The human decides each one. Nothing enters `journeys/` without that decision. The Spec projection refuses to sign a Spec while a journey its Feature ticket names is missing from `journeys/`, so this work comes before the first storm of the effort closes. It does not wait for the storms: a storm may run while this ticket is open.

## Never

- **Never commit a journey the human has not accepted.** A draft is a question until the human accepts it, edits it or rejects it. An edited journey is committed as edited.
- **Never draft two personas at once.** Each persona's journeys are drafted from that persona's seat alone. A journey is one user's path.
- **Never choose the Walking skeleton.** You recommend one, and the human decides.
- **Never write a Feature ticket's Journeys line, the Effort ticket's Walking skeleton line or a `walking-skeleton` label by hand.** The script below writes them. Judge none of its checks in your head: run it and read what it prints.
- **Never write `CONTEXT.md` other than through `/domain-modeling`.**

## Starting

1. Run `echo "${HARNESS_ASSIGNMENT:-none}"`. If it prints anything but `journeys-draft`, the launcher did not open this session on its assignment. Tell the human once that it is off its assignment, and carry on.
2. Read the ticket: `gh issue view <n> --comments`.
   - A **Journeys ticket** names its personas under Personas and the effort's features under Features. Its Effort ticket is its parent. Read that ticket too, for the effort's Why.
   - A **standalone Feature ticket** names its personas under Who and its one feature by its title. It has no Walking skeleton.
3. Work on the branch `journeys/<n>`. If it does not exist, create it from main: `git fetch origin` and then `git switch --create journeys/<n> --no-track origin/main`. If it exists, check it out: an earlier session committed the journeys on it, and its decisions stand.
4. Read the effort's words and places:
   - `CONTEXT-MAP.md`, for the contexts the features are in and how they relate;
   - each context's `CONTEXT.md`, for its words;
   - `context-model/` at each context's home where a storm has written it, for the exposed commands and read models a step can name;
   - every journey already in `journeys/`, so that a draft extends a journey where the path is one that exists already, and no second file says the same thing.

## Drafting from a persona's seat

Take the personas in the order the ticket lists them. For each one:

1. **Take the seat.** Say it in one line: the actor, the situation they are in and what they are trying to get done, in the words the ticket gives. Speak as that persona while you draft.
2. **Draft that persona's journeys.** Each is one path the persona takes across the features, from where they start to the outcome they came for. Draft the typical paths first. Each journey has:
   - a name, in the domain's words, holding no comma, since the Feature ticket's Journeys line parts names by commas;
   - the contexts it crosses;
   - the features it crosses, each written exactly as its Feature ticket's title, since that is how the journey is matched to its Feature tickets;
   - its steps, in order. Each step is a When: one exposed command of one context, with the data the outside sends, or one read model queried. Then it has a Then: the event the command publishes, with its data, or the rows the read model lists. A step has no Given: the earlier steps are the state. An id or a time the instance produces is captured from a Then and used by a later step as `${name}`. A step never names a policy, or a command only a policy issues. Use the names the Context model holds where a storm has written it, and the context's `CONTEXT.md` words where it has not yet. Leave out what no one knows yet, such as an event's data before its storm: the storm fills it in.
3. **Put each journey to the human, one at a time.** Show it as its steps in plain words, then ask: accept, edit or reject, with your recommendation first and the line of the ticket or the model it rests on. An edit may rename it, change, add or drop a step, or move it to another persona. Ask again until the human accepts it as it stands, or rejects it.
4. **Write each accepted journey** to its own file in `journeys/`, named after the journey in kebab case, ending `.yml`, in the shape the files already there use:

   ```yaml
   journey: Book a room
   contexts: [Room booking]
   features: [Room booking]
   steps:
     - when:
         context: Room booking
         command: Book room
         actor:
           name: Booker
           data: {staffMemberId: booker-1}
         data: {roomId: room-1, day: "2026-10-05"}
       then:
         event: Room booked
         data: {roomId: room-1, day: "2026-10-05", bookedBy: booker-1}
       captures:
         booking: bookingId
   ```

   Where an accepted draft extends a journey already in `journeys/`, the edit goes into that journey's file, and the human decides the edit as they would a new journey.

When every persona's drafts are decided, tell the human in one line how many journeys were accepted, edited and rejected.

## The journeys commit

Stage only `journeys/` and commit with the message written to a file (`git commit --file <file>`), so that the trailer keeps its own line:

```text
Accept the journeys of #<n>

<one line per accepted journey: its name and the personas it serves>

Deviations: none
```

**`Deviations:`** is on every commit this skill makes, and it is the message's last paragraph. Write `none`, or one `Deviations:` line per instruction of this skill you did not follow as written: the instruction, quoted; what you did instead; and why. The why is one of these: the instruction was wrong, an input was missing, two instructions contradicted, a tool was absent, or you did not follow it and noticed afterwards.

## Naming the journeys on the Feature tickets

From the repository's root, run the Journeys ticket script, its path under the base directory this skill was loaded from:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/journeys_ticket.py" name "$CLAUDE_PROJECT_DIR" <n>
```

It checks every journey in `journeys/` against the journey schema and refuses one that is not committed. It then writes the Journeys line on the Where of every Feature ticket an accepted journey crosses.

- **Exit 0**: show the human what it printed. A `crosses <feature>, which no Feature ticket here is` line names a feature no Feature ticket of this effort is titled. The feature may be another effort's, which is right. Or the name may be wrong: if so, fix the file with the human, commit the fix with its `Deviations:` trailer, and run it again. A Feature ticket that no accepted journey crosses keeps its placeholder. Ask the human whether a persona's path through it was missed.
- **Exit 2**: it wrote nothing, and it names why: a journey file that misfits the journey schema, a change not committed, or a ticket it cannot read. Fix the file, commit the fix with its `Deviations:` trailer, and run it again.

## The Walking skeleton

On a Journeys ticket the last decision is the effort's Walking skeleton: the accepted journey whose Feature tickets are stormed first and whose Slices are built first. A standalone Feature ticket has none. Skip to "Closing".

Put it to the human as one question. Recommend one journey first, the one that defines the system or holds the most doubt, and say why from the journeys and the tickets. Then list the other accepted journeys. Once the human has chosen, run:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/journeys_ticket.py" skeleton "$CLAUDE_PROJECT_DIR" <n> "<the chosen journey's name>"
```

It writes `Walking skeleton: <journey>` on the Effort ticket and labels `walking-skeleton` each Feature ticket the journey crosses. Where Slice tickets are already open, it also labels each one the journey's Journey test needs. The Slice-ticket job labels the ones it opens later.

- **Exit 0**: show the human what it labelled.
- **Exit 2**: it wrote nothing, and it names why, such as a journey `journeys/` lacks or one that crosses no Feature ticket of the effort. Settle it with the human and run it again.

## Closing

Push the branch (`git push --set-upstream origin journeys/<n>`) and open its pull request to main, titled `Journeys: <the ticket's title>`. Its body names each accepted journey and ends `Closes #<n>`. Give the human the pull request. Merging it puts the journeys on main, where the Spec projection reads them when a storm closes.
