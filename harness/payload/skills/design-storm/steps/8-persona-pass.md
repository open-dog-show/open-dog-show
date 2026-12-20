# Step 8: The persona challenge pass (optional)

One human at the board has nobody to disagree with. The pass lets personas speak for the roles the feature serves, each challenging the complete board under a charter, before the write-up fixes Rules and Scenarios onto it.

1. **Offer it.** Name the roles in the Feature ticket's Who, and give the cost: about 50,000 tokens per persona. The human picks the roles, or skips the pass.
2. **A skipped pass** leaves no commit. Go to step 9.
3. **Draft one brief per role**: a mission, one line of what that role looks for, and two to five areas to look at, each from the Feature ticket, `CONTEXT.md` or the board. For the role the human names as the feature's primary user, propose the mission "walk the feature as its user". The human confirms the briefs in one batch.
4. **Write the briefs file**, outside the repository, in the shape the script reads. Give the script both files by absolute path: `uv run --directory` runs it from the Payload's project, where a relative path would point.

   ```yaml
   feature: <the Feature ticket's number>
   journeys_ticket: <the Journeys ticket's number; leave the line out when there is none>
   personas:
     - role: show secretary
       mission: Read the board as the person who runs the closing week with it.
       areas: [the closing week, the lists the catalogue printer needs]
     - role: first-time exhibitor
       mission: Walk the feature as its user.
       areas: [entering one dog, paying the fee]
       walk: true
   ```

5. **Run the skill's persona script** from the repository's root, its path under the base directory this skill was loaded from:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/persona_pass.py" "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" <briefs-file> <debriefs-file>
   ```

   It runs every persona at once, each headless on the persona pass's Model assignment with no tools, on the board's text rendering, the Feature ticket and `CONTEXT.md`, never the code. The rendering is the model check's `--render`: every sticky as the board view groups it, the actors with what they act for, each aggregate's invariants, and the stages each command is allowed in and each event moves to, then any Slice already written. It writes each persona's debrief to the debriefs file, and posts the walking persona's Walk on the Journeys ticket as draft input.

   - **Exit 0**: every persona debriefed.
   - **Exit 1**: a persona's model was unavailable. **Exit 2**: a persona failed, or the script refused its inputs. Quote what it printed. The debriefs that came back are in the file all the same; ask the human whether to triage those or to rerun the pass.
   - If this skill has no `scripts/` folder, tell the human that this Payload does not ship the pass, and go to step 9 as for a skipped pass.

Read the debriefs file. Each proposal is already a Hot spot in the format, raised by `persona:<role>`, with its basis; only `raised` is left to you. None is a `branch`: the pass runs on a board with none parked, and a persona's "what if" comes back as `unsure` or `risk`. Merge duplicates across personas, and put the proposals to the human in multi-select rounds of at most five, as small as a batch (STORM-IDIOM.md, "A batch"), the rank and the basis beside each question:

- **A kept proposal** is written as a Hot spot, with `raised` set to this storm, and grilled like any other.
- **A dismissal that states a new fact** sends the fact to the model, in a batch, or to the glossary batch of the write-up.

Commit the triage with `Storm-step: 8 persona-pass` and a `Persona-triage: <role> kept <n> dismissed <m>` trailer per persona.

**Leave when** the human has skipped the pass, or has kept or dismissed each proposal.
