# Step 0: Framing

The storm reads its ticket and what is on file instead of asking again.

1. **Read the scope.** The storm ticket's Scope names the capabilities, the contexts they are keyed to, and the events one step across each edge. A ticket a Fit check opened names the items ruled Big Picture; one a paused Design storm opened names its boundary Hot spot; one the Feature cut's one-session route opened names one capability, and holds the `/grill-with-docs` thread it came from under **The thread**. Read that Hot spot from the paused branch, never from a checkout of it: `git show origin/<branch>:<context-file>`.
2. **Read what is on file.** `CONTEXT-MAP.md`, `CONTEXT.md`, and the capability list the scope comes from: the wayfinder map's What list at charting, the Effort ticket's feature list after the Feature cut, with each Feature ticket cut from a scope capability, or the thread's What list on a ticket the one-session route opened. With no `CONTEXT-MAP.md`, the scope is the whole effort.
3. **Write the board.** `storm` is the ticket's title. Write one `scope` line per capability, with `was` and `contexts` both the contexts the list keys it to now, empty for none, and `features` the Feature tickets cut from it, where there are any. `was` is never changed after this step. Leave `events` empty.
4. **Ask two questions**, one at a time. Who else knows this domain, and can they be asked when a Hot spot needs them? Which persona seats should step 3 use, if any? The answers go into the commit's body, since no file holds them.

Commit with `Storm-step: 0 framing`.

**Leave when** the board holds the scope and the human has answered both questions.
