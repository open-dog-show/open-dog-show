# Step 5: Swimlanes

A swimlane is a stretch of the timeline that runs in parallel to another: a different process, a different department, a different kind of case. Swimlanes are often a reliable clue to different bounded contexts, and sometimes they are just an if statement somewhere. Step 7 weighs which.

1. **Propose swimlanes** a few events at a time: a name in the domain's words, and the events that run in it.
2. **The human decides.** Set `swimlane` on each event decided. An event the human leaves out of every swimlane keeps none.

Commit each batch with `Storm-step: 5 swimlanes`.

**Leave when** every event is in a swimlane, or the human left it out of one.
