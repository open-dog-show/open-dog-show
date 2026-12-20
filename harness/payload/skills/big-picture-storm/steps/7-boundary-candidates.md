# Step 7: Boundary candidates

A boundary is found in the flow of events, not by asking where it runs. Propose each candidate with its evidence from the board, and let the human decide, broad first: a broad boundary is the cheaper one to have wrong.

1. **Propose one candidate at a time**, a context's name and the events it holds, with its evidence:
   - the pivotal events that bracket it;
   - the swimlane it follows;
   - the actors on it;
   - the conflicting wordings at its edge, since boundary events are often the ones with different wordings.
2. **Start broad.** Propose the fewest contexts the evidence supports, then ask whether any should split. When the human settles on no split, keep the broader context.
3. **The human decides each candidate**: accepted, renamed, merged into another or rejected. A candidate the human cannot decide now is a Hot spot whose `about` names it.
4. **Key the scope.** For each scope line, ask which decided context holds the capability. A capability that legitimately spans contexts is keyed to each, with `spans: true` on the human's say-so; any other line is keyed to one context.
5. **A capability beyond the scope** the human accepts, such as one a new context implies, goes to `proposed` with its impact and its context. After the Feature cut, the close posts it on the storm ticket's parent: a proposed Feature entry on the Effort ticket, a line of the close's comment on a standalone Feature ticket.

The decided contexts live in this step's commit bodies until step 8 writes them to the map; only the scope's `contexts` and `spans` change on the board. Commit each batch with `Storm-step: 7 boundary-candidates`.

**Leave when** every candidate is decided and every scope line is keyed to a decided context.
