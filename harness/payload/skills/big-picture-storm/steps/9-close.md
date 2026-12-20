# Step 9: The close

The storm closes when the board check passes and the human confirms it.

1. **Apply every closed Hot spot ticket** (STORM-IDIOM.md, "Applying a closed Hot spot ticket"). While any is open, the close waits: push the branch, tell the human which tickets it waits for, and end the session. The storm resumes here.
2. **Run the board check** over the storm branch's own commits. It posts nothing:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.big_picture_storm.program close "$CLAUDE_PROJECT_DIR" "$CLAUDE_PROJECT_DIR/big-picture-board.yml" --storm-base origin/main
   ```

   - **Exit 0**: the board fits.
   - **Exit 1**: each `refused:` line is an open Hot spot, which sends the close back to its first condition, or a Fit check signal that does not fit, which returns the storm to step 7.
   - **Exit 2**: an input could not be read. Fix what it names and run it again.
   - **Each `deviation:` line** names a mandatory step with no `Storm-step` commit, or a trailer that names no step. It fails nothing. Show it to the human as the check printed it, and write it into no `Deviations:` trailer, which holds only what you report yourself.
3. **Ask the human**: "Do you close the storm?" Only their yes closes it.
4. **After the Feature cut, post the result** once the human said yes. The storm ticket is a sub-issue of its parent, the Effort ticket or a standalone Feature ticket; run the check again with that parent and the storm ticket, before the board is deleted. At charting, and on a ticket the one-session route opened with no parent, skip this step:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.big_picture_storm.program close "$CLAUDE_PROJECT_DIR" "$CLAUDE_PROJECT_DIR/big-picture-board.yml" --storm-base origin/main --parent <parent-ticket> --storm <storm-ticket>
   ```

   - **Exit 0**: it posted one comment on the parent naming each capability the storm re-keyed, and each `proposed` capability as a proposed Feature entry, or as a line of the comment on a standalone Feature ticket, which holds no proposed list. A rerun writes nothing twice. The next Feature review re-cuts the affected Feature tickets whose storm has not started.
   - **Exit 2**: the tracker failed. Run it again; what it already wrote is not written twice.

Then make the close commit: delete the board (`git rm big-picture-board.yml`) and commit with `Storm-step: 9 close` and its `Deviations:` trailer. Push the branch and open the storm pull request to main, titled `Storm: <the storm ticket's title>`, its body naming the contexts the map gained, split, merged or retired, and ending `Closes #<storm-ticket>`:

```bash
gh pr create --base main --head <branch> --title "<title>" --body-file <file>
```

Give the human the link. Ask for a merge commit, not a squash, so the branch's trailers stay on main. Its merge closes the storm ticket; a Design storm paused for this one then resumes at its step 0.

**Leave when** the board check passes, the human has confirmed the close, and the storm pull request is open.
