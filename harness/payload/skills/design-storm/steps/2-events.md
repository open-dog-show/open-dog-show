# Step 2: Events on one path

Build one baseline path of events, as quickly as you can, to the outcome the Why names. Leave the alternatives for later: a board explored from every opening branch at once floods the human with what-ifs.

- **An event is a fact of the domain, named in the past tense** in the domain's words: `Entry submitted`, not `Submit entry` and not `EntryService called`.
- **Walk the path in order.** Propose the next few events, then ask "What happens next?", or "What must have happened before this?" where the path has a gap.
- **Park each branch.** An alternative outcome, a failure, a what-if or an exception becomes a Hot spot of kind `branch` whose `about` names the event it branches from. It is not grilled and never ticketed: step 6 explores it.
- **Place each event by where it comes from:**
  - an event of this context goes into `context.yml`'s `ungrouped.events` until step 5 places it under an aggregate;
  - an event another context publishes and this one consumes goes into `consumed_events`, with its `source` context;
  - an event that happens at a time, not in response to a command, goes into `time_triggered_events`.
- **Leave fields for later.** Step 5 asks for each event's data.

Commit each batch with `Storm-step: 2 events`.

**Leave when** the path reaches the outcome the Why names and the human agrees that nothing is missing on it. Each branch must be parked as a `branch` Hot spot.
