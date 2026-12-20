# The storm idiom

How every storm is run, the Design storm and the Big Picture storm alike: the agent proposes in small batches, the human decides every sticky, and each decided batch is one commit on the storm branch. A storm skill's own file holds its recipe; this file holds what the recipes share.

- [The launcher](#the-launcher)
- [A batch](#a-batch)
- [Writing and checking a batch](#writing-and-checking-a-batch)
- [The commit and its trailers](#the-commit-and-its-trailers)
- [The echo](#the-echo)
- [Hot spots](#hot-spots): [the format](#the-format), [raising and grilling](#raising-and-grilling), [deferring to a Hot spot ticket](#deferring-to-a-hot-spot-ticket), [a boundary Hot spot](#a-boundary-hot-spot), [applying a closed Hot spot ticket](#applying-a-closed-hot-spot-ticket)
- [A capability outside the feature](#a-capability-outside-the-feature)

## The launcher

A storm runs on its Model assignment, so the human opens it from a terminal at the repository's root, never by typing the skill's name into a session that runs on another model. For a Design storm on Feature ticket `<n>`:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-harness}" python -m payload.programs.launcher "$PWD" design-storm <n>
```

A Design storm reopened on a Slice the Translation returned is opened the same way, with the Translation's `translation:` line quoted whole as the last argument:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-harness}" python -m payload.programs.launcher "$PWD" design-storm <n> "<the translation: line>"
```

It opens `claude --model <the assigned model> "/design-storm <n>"` and hands the session its assignment in `HARNESS_ASSIGNMENT` and `HARNESS_ASSIGNED_MODEL`, which the Session record carries for the comparison with the model that answered. It exits 2 and opens nothing when the key has no skill or no model to run.

At the start of a session, run `echo "${HARNESS_ASSIGNMENT:-none}"`. If it prints `none`, the launcher did not open this session: tell the human once that the storm is off its assignment, and carry on. That choice is theirs, and the Session record shows it.

## A batch

- **Small.** Propose as many stickies as the human can judge at a glance, five at most: a long list anchors the human on your draft.
- **Numbered, one line each.** Give the sticky's kind and its name in the domain's words, then where it comes from: a Feature-ticket line, a `CONTEXT.md` term, an element already on the board, a path in the code, an answer the human gave.
- **Grounded.** Propose from the given material only: the Feature ticket, the context's `CONTEXT.md`, `CONTEXT-MAP.md`, the Context model and, read-only, the code. Where the material says nothing, ask the open question instead of inventing a candidate.
- **Closed by "What is missing?"**, asked about the part of the board the batch covers.
- **Decided per number.** The human accepts, renames or rejects each candidate, and adds what is missing. An unanswered number is not accepted: ask about it again.
- **In the human's words.** Use the names the human gives. A word that `CONTEXT.md` lacks is a new term for the write-up's glossary batch.

## Writing and checking a batch

Once the human has decided, write exactly the decided stickies into `context-model/` and run the draft model check:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.model_check "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}"
```

- **Exit 1**: a file misfits even the draft shape, so it cannot be read. Fix what the batch wrote and run it again; never commit a batch that fails here.
- **Exit 0**: the batch can be committed. Each `gap:` line is something the close will demand. Read the gaps for what later steps owe, and raise none of them as a batch now.

Then rebuild the board page, which the human keeps open and refreshes:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.board_view.program board "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" "${TMPDIR:-/tmp}/design-storm-board.html"
```

On the first batch of a session, give the human the page's path once.

## The commit and its trailers

Stage only the model files (`git add` on `context-model/` at the context's home) and commit with the message written to a file (`git commit --file <file>`), so that every trailer keeps its own line:

```text
Storm <feature>: <what the batch decided, in a few words>

<one line per decided sticky, as the echo shows it>

Storm-step: 2 events
Deviations: none
```

The trailers form the message's last paragraph, with nothing after them:

- **`Storm-step: <n> <name>`**, on every batch of a step, its value exactly as the skill's step table gives it. A commit that is no batch of a step, such as a merge from main, a Hot spot's resolution or a ticket number set on a Hot spot, carries none.
- **`Storm-reopened: <n> <name>`**, on the one commit that reopens a signed storm on a Slice the Translation returned, naming the step it enters. The missing-step check at the close then owes only the steps from that one on.
- **`Deviations:`**, on every commit the skill makes. Write `none`, or one `Deviations:` line per instruction you did not follow as written: the instruction, quoted; what you did instead; and why: the instruction was wrong, an input was missing, two instructions contradicted, a tool was absent, or you did not follow it and noticed afterwards.
- **A step's own trailers**, where its file names them, such as `Confirmed:` at step 1.
- **`Hot-spot-resolved: <name> (#<ticket>) about <names> — <answer>`**, one per Hot spot the commit resolves; leave out ` (#<ticket>)` for one answered without a ticket.

## The echo

After each commit, print the batch and nothing else of the board:

```text
+ event Entry submitted
~ command Enter dog → Submit entry
- policy Waive fee
? hot spot fee-for-a-second-dog: Does a second dog pay the full fee?
```

`+` is added, `~` renamed or changed, `-` rejected and `?` a Hot spot raised. Then list the open Hot spots, each by its name and its question, and ask the human to refresh the board page.

## Hot spots

A Hot spot is an open question on the board. Only open Hot spots exist: resolving one deletes its entry, and the resolving commit's trailer keeps the answer.

### The format

A Hot spot is an entry in `context.yml`'s `hot_spots`, in one format, whoever raised it:

| Field | What it holds |
|---|---|
| `name` | a kebab-case slug, its only identity |
| `question` | one question the human can answer or dismiss |
| `kind` | `unsure`, `disagreement`, `risk`, `branch` or `assumption` |
| `about` | the element, Rule or Slice names it concerns, or `context` for a structural question |
| `raised_by` | `facilitator`, `human`, `persona:<role>`, `feature-ticket`, `translation` or `stop:<kind>` |
| `basis`, `basis_detail` | `given`, `belief` or `suspicion`, and one sentence on it |
| `why` | one sentence from the raiser's seat: why it matters |
| `answer_by` | the human, or the stakeholder role that must answer |
| `boundary` | `true` when it asks where the context's edge runs |
| `raised` | `feature`, the feature's name, and `date`, today's date (`date +%F`) |
| `ticket` | the Hot spot ticket's number, set only once it is deferred |

### Raising and grilling

Raise a Hot spot when someone is unsure, when two views differ, when a step is risky, when a branch is parked, or when an assumption is not confirmed. Put it to the human at once as one question:

1. your recommended answer first, grounded in the board and the given material;
2. then the alternatives;
3. "Defer it to a Hot spot ticket" last.

Recommend deferring when `answer_by` is a stakeholder not in the session, when the answer needs a fact from outside the given material, or when the Hot spot is a boundary question.

An answered Hot spot is not written as an entry: its answer is written as model content in the batch being committed. A `branch` Hot spot is not grilled. It is written as an entry and parked for the step that explores branches, and it never becomes a ticket.

### Deferring to a Hot spot ticket

1. Write the entry, without `ticket`, and commit it with the batch it was raised in.
2. Run the Hot spot ticket program on the entry's name. It pushes the branch, so the ticket's session can read it, and opens the Hot spot ticket, `Hot spot: <question>` labelled `hot-spot`, as a sub-issue of the Feature ticket, its body holding the entry's fields and the storm branch:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.hot_spot_ticket "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" <feature-ticket> <name>
   ```

   **Exit 2**: it opened nothing, and says why: no open Hot spot has that name, it is a `branch`, it already has a ticket, its batch is not committed, or the checkout is not the storm branch. **Exit 1**: the ticket opened but could not be added under the Feature ticket. Carry on with its number as for exit 0, never rerunning the program, and tell the human to add it as a sub-issue by hand.
3. Set `ticket` on the entry to the number it printed, and commit that alone, with a `Deviations:` trailer and no `Storm-step`.
4. Tell the human how to open the ticket's session, in a fresh terminal at the repository's root, on its own Model assignment:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-harness}" python -m payload.programs.launcher "$PWD" hot-spot-session <ticket>
   ```

The storm carries on past an open ticket. The close waits for every one.

### A boundary Hot spot

In a Design storm, ask whether any answer to it would change the set of contexts: split one, merge two, add one or retire one.

- **It would.** Pause the storm. Write the entry, with `boundary: true` and without `ticket`, and commit it with the batch it was raised in. Run the pause, which pushes the branch and opens the Big Picture storm ticket, labelled `wayfinder:storm`, under `<parent>`: the Effort ticket, or the Feature ticket itself when it is standalone:

  ```bash
  uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.big_picture_storm.program pause "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" <feature-ticket> <parent> <name>
  ```

  **Exit 1**: it opened nothing, and says why. **Exit 2** with a ticket number printed: the ticket opened but could not be put under its parent; carry on with its number and tell the human to add it by hand. Set `ticket` on the entry to the number it printed, commit that alone with a `Deviations:` trailer and no `Storm-step`, push the branch and end the session. When that storm has merged, closing its ticket, this storm resolves the Hot spot, resumes at step 0 and confirms Where against the new map.
- **It would not**: the answer moves one event or capability between contexts that exist. Defer it to a Hot spot ticket. Its session runs `/domain-modeling` on `CONTEXT-MAP.md` in a pull request of its own to main. Once that merges, merge `origin/main` into the storm branch, with a `Deviations:` trailer on the merge commit, and resolve the Hot spot.

### Applying a closed Hot spot ticket

At the start of every batch and on every resume, list the Hot spots whose `ticket` is closed:

```bash
gh issue view <ticket> --json state,stateReason,comments
```

For each closed ticket:

- **Closed as completed**: its last comment holds the decided answer. Write that answer into the model and delete the entry.
- **Closed as not planned**: the Hot spot was rejected. Its last comment holds the reason. Delete the entry, with that reason as the answer.
- **An answer that would change the set of contexts**: the ticket's session found the boundary question bigger than the storm judged it. Pause the storm as for such a boundary Hot spot (above), and resolve the entry once the Big Picture storm has merged.

Commit each resolution alone, with its `Hot-spot-resolved:` trailer and a `Deviations:` trailer. Tell the human what each answer changed on the board.

## A capability outside the feature

When the storm finds an actor, goal or rule that falls outside the Feature ticket's scope, propose it to the human as a capability, never as a sticky. If they accept it, write it onto the Effort ticket as a proposed Feature entry, its capability line, the impact it serves and its context:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.feature_review.program propose "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" <effort-ticket> "<capability>" "<impact>" "<context>" "the storm of #<feature-ticket>"
```

With no Effort ticket, propose a new standalone Feature ticket instead.
