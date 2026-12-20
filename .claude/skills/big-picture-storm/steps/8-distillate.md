# Step 8: Distillate

What the storm keeps is its distillate, not its board. Call the Skill tool with "domain-modeling" for each part, and let it write the files:

1. **`CONTEXT-MAP.md`**: the decided contexts in its `## Contexts`, their relationships with their direction in `## Relationships`, the events that cross an edge, and the pivotal events, in timeline order, in `## Pivotal events`. Contexts outside the scope stay as they are.
2. **`CONTEXT.md`**: the terms the storm settled, each differing wording that turned out to be two meanings as two terms.
3. **The capability list**, re-keyed on the new map. At charting, edit each scope capability's `- Context:` line on the wayfinder map's What list to its decided contexts (`gh issue edit <map> --body-file <file>`, the body read just before). After the Feature cut, leave the storm ticket's parent, the Effort ticket or a standalone Feature ticket, to the close, which posts the change. On a ticket the one-session route opened, edit the `- Context:` line of the thread under its **The thread** instead (`gh issue edit <storm-ticket> --body-file <file>`, the body read just before), so the session that proposes the thread again finds it keyed.

Check that each scope line's `contexts` on the board matches what the list now says. Stage the map, the glossary and the board, and commit with `Storm-step: 8 distillate`.

**Leave when** `/domain-modeling` has written the map and the glossary, and every scope line is keyed to a context on the new map.
