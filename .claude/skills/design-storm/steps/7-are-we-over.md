# Step 7: Are we over?

The human judges whether the board is complete. Two checks help them do so, and only the human declares it.

1. **Every path ends in a stable state.** Walk each path with the human, the baseline path and each branch, and ask: "Once this happens, does anything still have to happen right away?" Where something does, the board is not complete: go back to the step that adds it.
2. **The grammar has no holes.** Run the draft model check (STORM-IDIOM.md, "Writing and checking a batch"). Its gaps that name a grammar rule, such as an event with no cause, a command with no source or no fulfiller, or a policy with no trigger, are holes in the board. Put each hole to the human, and either fix it in a batch or raise it as a Hot spot. Gaps that the write-up or the close will fill, such as missing Slices, Rules or Scenarios, stay open for now.
3. **The field trace.** Where the check lists field-trace candidates, each one is a read-model field with no source event field, or an event field with no command field, state, clock or id behind it. Put each to the human, who disposes of it in one of three ways:
   - **the missing field or event is added**, in a batch;
   - **the field is accepted** as renamed, derived, composed or consumed from another context: record it as a `Field-trace: <element>.<field> — <renamed from, derived from, composed of or consumed from what>` trailer on this step's commit;
   - **a Hot spot is raised.**

   Where the check lists none, there is nothing to dispose of.
4. **The declaration.** Ask the human: "Is the board complete?" Only their yes ends the step.

Commit with `Storm-step: 7 are-we-over`, or an empty commit when the step changed no file.

**Leave when** the human has declared the board complete, every grammar hole is fixed or a Hot spot, and every field-trace candidate is disposed of.
