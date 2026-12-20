# Step 3: Sources of events

For each event on the path, ask what causes it. Every event has exactly one kind of source:

- **A command and its actor.** The command is named in the imperative, `Submit entry`. It goes into `ungrouped.commands` with its `actors`. Write each new actor into `actors` with its `identity` field, and ask who it acts for: the identities it acts on behalf of go into its `acts_for`, empty when it acts for no one.
- **An external system.** Ask for all three of its lists: the commands it fulfils (`fulfils`, each with its fields), the events it triggers (`triggers`) and the commands it issues (`issues`).
- **The clock.** The event is time-triggered and stays in `time_triggered_events`.
- **A policy.** It reads "Whenever <event>, then <command>". Write it into `policies` with its `triggers` and the one command it `issues`.

**A policy issues exactly one command.** When the human says "whenever X, do A and B", ask "If A fails, must B still happen?":

- **No, B does not depend on A.** Write two policies, each with its own command. Each is retried alone.
- **Yes, B depends on A's outcome.** B's policy triggers on A's event instead of on X.
- **A is fulfilled by an external system.** B's policy triggers on the event of this context that records A's outcome, never on an event the outside triggers.

A policy that issues one command once for each matching instance, as in "whenever entries close, lapse every pending entry", still issues one command.

A policy that needs data to decide names the read model it consults (`consults`), which step 4 builds.

Commit each batch with `Storm-step: 3 sources`.

**Leave when** every event on the path has its source, and every command has an actor, a policy or an external system that issues it.
