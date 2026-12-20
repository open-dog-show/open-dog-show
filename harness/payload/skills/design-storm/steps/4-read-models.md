# Step 4: Read models

Every command an actor issues follows a decision, and so does every command a policy issues on data. For each such decision, ask "What does the <actor or policy> look at to decide this?".

- A read model has a name, its field names (`fields`) and its `readers`, the actors who read it. It goes into `context.yml`'s `read_models`.
- A policy that consults one names it under the policy's `consults`.
- Field names are the names the events will carry where they can be. Step 7 traces each read-model field back to a field of an event, and a renamed field shows up there as a hit.
- "None needed" is a valid answer for a decision made on what the actor already knows. Record it in the batch's commit body, so a resumed session does not ask again.

Commit each batch with `Storm-step: 4 read-models`.

**Leave when** every decision an actor or a policy takes has its read model with field names, or the human's "none needed".
