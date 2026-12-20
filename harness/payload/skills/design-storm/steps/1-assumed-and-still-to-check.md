# Step 1: Assumed and Still to check

The Feature ticket's Assumed section holds what rests on the human's say-so, and Still to check holds decisions taken on a memo or a prototype and not yet tested. The storm takes both line by line, in batches of a few lines.

For each line, ask the human: "Does this hold?". Then do one of two things:

- **Confirm it**, with what confirmed it: the human's say-so in this session, a source they name, or a test they ran. Each confirmed line becomes a `Confirmed: <the line> — <what confirmed it>` trailer on the batch's commit, so the Spec can list what the storm settled.
- **Raise it as a Hot spot** of kind `assumption`, raised by `feature-ticket`, and grill it at once (STORM-IDIOM.md, "Raising and grilling"). An answer turns it into a confirmed line, or into model content when it decides a sticky.

A line that an earlier step already settled is confirmed by that step's answer.

Commit each batch with `Storm-step: 1 assumed-and-still-to-check`. A batch that writes nothing into a file is an empty commit that carries its `Confirmed:` trailers.

**Leave when** every line of both sections is either confirmed in a trailer or is a Hot spot.
