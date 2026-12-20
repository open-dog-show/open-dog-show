# Step 3: The persona challenge pass (optional, unmeasured)

Nobody knows the whole story, and one human at the board is one seat. Personas speak for the other seats, each challenging the walked timeline under a charter. The pass was measured on a Design storm only: here it runs **unmeasured**, so say so when you offer it.

1. **Offer it.** Name the persona seats the human gave at framing, and the cost: about 50,000 tokens per persona. The human picks the seats, or skips the pass.
2. **A skipped pass** leaves no commit. Go to step 4.
3. **Draft one brief per seat**: a mission, one line of what that seat looks for, such as "the events your role sees that the timeline does not hold", and two to five areas, each from the storm ticket, `CONTEXT.md` or the timeline. No persona walks a feature here. The human confirms the briefs in one batch.
4. **Write the briefs file**, outside the repository, its `feature` the storm ticket's number, with no `journeys_ticket`:

   ```yaml
   feature: <the storm ticket's number>
   personas:
     - role: front-desk receptionist
       mission: Name what happens at the desk that the timeline does not hold.
       areas: [arriving guests, the end of a stay]
   ```

5. **Run the skill's persona script** from the repository's root, its path under the base directory this skill was loaded from, both files by absolute path:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/timeline_persona_pass.py" "$CLAUDE_PROJECT_DIR" <briefs-file> <debriefs-file> --board "$CLAUDE_PROJECT_DIR/big-picture-board.yml"
   ```

   Each persona reads the timeline as text, open Hot spots first, with the storm ticket and `CONTEXT.md`, never the code. **Exit 0**: every persona debriefed. **Exit 1**: a persona's model was unavailable. **Exit 2**: a persona failed, or the script refused its inputs. Quote what it printed; the debriefs that came back are in the file all the same, so ask the human whether to triage those or rerun.

Read the debriefs file. Each proposal is a Hot spot in the format, raised by `persona:<role>`; set `raised` to this storm. A persona proposes a missing event, actor or system and never places one. Merge duplicates, and put the proposals to the human in rounds of at most five, the rank and the basis beside each:

- **A kept proposal** is decided at once, as a batch that places the event, actor or system, or becomes a Hot spot grilled like any other.
- **A dismissal that states a new fact** sends the fact to the board in a batch.

Commit the triage with `Storm-step: 3 persona-pass` and a `Persona-triage: <role> kept <n> dismissed <m>` trailer per persona.

**Leave when** the human has skipped the pass, or has kept or dismissed each proposal.
