# Step 0: Framing

The storm reads the Feature ticket instead of asking again. Its six sections are Why, Who, Where, Bound by, Assumed and Still to check.

1. **Ask only what is missing.** For each of Why, Who, Where and Bound by that is empty or too thin to storm from, ask one question. Write each answer back into its section of the Feature ticket (`gh issue edit <n> --body-file <file>`), since the ticket, not the transcript, is what a later session reads.
2. **Confirm Where.** The bounded context Where names must be a context on `CONTEXT-MAP.md`. Check each event or read model Where says the feature consumes, and each event it publishes, against the neighbouring contexts on the map. A mismatch is a boundary Hot spot (STORM-IDIOM.md, "A boundary Hot spot"). With no context map, say so and confirm the context's name with the human.
3. **Read what is on file.** Read the context's `CONTEXT.md` and, where the context already has one, its `context-model/`. An existing model is the board this storm starts from: its elements stand until the human changes them, and its lifecycles are the stages step 5 starts from.
4. **Read the code as evidence only.** Where the context has code that the model does not describe, you may propose candidates from it in later steps, always naming the path, but what the code does is not what it should do. Nothing enters the model from the code unless the human decides it.

On a storm's first framing, with no `context-model/` yet, write `context-model/context.yml` holding only `context: <the context's name>`, since step 1 writes into it.

Commit with `Storm-step: 0 framing`, or an empty commit when nothing changed on the branch. After a pause for a Big Picture storm, framing runs again, with Where confirmed against the new map.

**Leave when** the four sections hold what the storm needs, Where names a context on the map with its neighbouring events confirmed or raised, and the commit is made.
