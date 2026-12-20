# Step 10: The close

The storm closes when four conditions hold. The human judges two of them, and programs check the other two.

1. **No Hot spot is open.** Apply every closed Hot spot ticket (STORM-IDIOM.md, "Applying a closed Hot spot ticket"). While any ticket is still open, the close waits: push the branch, tell the human which tickets it waits for, and end the session. The storm resumes here.
2. **The model check passes in strict mode**, over the storm branch's own commits:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.model_check "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" --strict --storm-base origin/main
   ```

   - **Each `error:` line** is a gap the close refuses. A gap is a decision, so put each one to the human as a batch, with the trailer of the step it belongs to, and run the check again.
   - **Each `deviation:` line** names a mandatory step that has no `Storm-step` commit, or a trailer that names no step. A reopened storm owes only the steps from the one its `Storm-reopened` trailer names. It fails nothing. Show it to the human as the check printed it. It is the check's record, not yours: write it into no `Deviations:` trailer, which holds only what you report yourself.
3. **Every path ends in a stable state.** The human declared this at step 7. Ask whether anything since then has changed it.
4. **The human is satisfied with the board.** Ask: "Do you close the storm?" Only their yes closes it.

Then make the close commit, empty, with `Storm-step: 10 close` and its `Deviations:` trailer, and run the Spec projection on the storm branch:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.spec_projection.program close "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}"
```

- **Exit 0**: it pushed the branch, wrote the Spec as the storm pull request's body, opening the pull request `Storm: <feature>` to main when there was none, and wrote the Spec into the Feature ticket below its six sections, unless the ticket is labelled `signed`: a reopened storm's ticket keeps its signed Spec until the merge. Give the human the pull request's link. Merging it signs the Spec. Ask for a merge commit, not a squash, because the Spec lists what the branch's trailers hold.
- **Exit 1**: it wrote nothing. Each `refused:` line is an open Hot spot, which sends the close back to its first condition, or a journey the Feature ticket's Where names that is missing from `journeys/`, which waits on the Journeys ticket: tell the human and end the session. Any other line names what failed. Fix it and run the projection again.

**Leave when** the strict check passes, the human has confirmed the close, and the Spec projection has opened or updated the storm pull request.
