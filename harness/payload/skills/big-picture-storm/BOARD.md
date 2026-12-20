# The Big Picture board

How a Big Picture storm keeps its board, and the commands it runs on it. Everything else a storm shares is in STORM-IDIOM.md.

- [The shape](#the-shape)
- [Writing and checking a batch](#writing-and-checking-a-batch)
- [The launcher](#the-launcher)
- [Deferring a Hot spot](#deferring-a-hot-spot)

## The shape

The board is `big-picture-board.yml` at the repository's root, on the storm branch only:

```yaml
storm: <the storm ticket's title>
scope:                          # step 0; step 8 re-keys `contexts`
  - capability: <a capability line of the scope>
    was: [<its contexts when the storm began>]
    contexts: [<its contexts now>]
    features: [<its Feature tickets, after the cut>]
    spans: true                 # step 7: the human ruled it spans its contexts
events:                         # in timeline order from step 2
  - name: <a past-tense fact>
    pivotal: true               # step 4
    swimlane: <its swimlane>    # step 5
    actors: [<the people on it>]    # step 6
    systems: [<the external systems on it>]
proposed:                       # capabilities beyond the scope the human accepted
  - {capability: <line>, impact: <impact>, context: <context>}
hot_spots: []                   # STORM-IDIOM.md's format
```

## Writing and checking a batch

After writing a batch, check it against the board's schema and rebuild the timeline page, which the human keeps open: swimlanes as rows, events in order, pivotal events as markers and open Hot spots first:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.board_view.program timeline "$CLAUDE_PROJECT_DIR/big-picture-board.yml" "${TMPDIR:-/tmp}/big-picture-board.html"
```

Exit 1 names what misfits the schema: fix what the batch wrote, and never commit it. On the first batch of a session, give the human the page's path once. Stage only the board (`git add big-picture-board.yml`), and commit as STORM-IDIOM.md says, with the step's `Storm-step` trailer.

## The launcher

The human opens the storm from a terminal at the repository's root, on its Model assignment:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-harness}" python -m payload.programs.launcher "$PWD" big-picture-storm <storm-ticket>
```

## Deferring a Hot spot

A Hot spot is raised and grilled as STORM-IDIOM.md says; its `about` names an event, a swimlane, an actor, a system or a boundary candidate, and `raised.feature` is the storm's name. A deferred one goes to a Hot spot ticket under the storm ticket, read off the board:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.hot_spot_ticket "$CLAUDE_PROJECT_DIR" <storm-ticket> <name> --board "$CLAUDE_PROJECT_DIR/big-picture-board.yml"
```

Its exits are as STORM-IDIOM.md gives them. A boundary question is this storm's own, so its ticket settles no map: its answer comes back to the board, and this storm's distillate carries it. The close waits for every open Hot spot.

