# Step 5: Discover Aggregates

Group the commands and events in `ungrouped` around the local responsibilities that decide how a command is answered. Propose one candidate aggregate at a time, as the cluster of commands and events it would decide, and ask its questions in this order. Its name comes last, so that a name does not settle the grouping before the questions have.

1. **Responsibility.** "What is this responsible for knowing or deciding?" Write each answer as one sentence under `responsibilities`.
2. **Invariants.** "What must always be true of this, no matter what?" Name each invariant and state it once, as one sentence under `invariants`. Then read the sentence aloud again with "always" and "immediately" added, and sort it by the answer:
   - **It always holds, but may hold late.** Then it is no invariant of the aggregate but a policy's Rule. Move it to the policy that restores it, raised at step 3 or added now.
   - **It must hold now, across other instances or other aggregates**, as "no two bookings hold the same room on the same day" does. Keep it as the aggregate's invariant; its statement names the other instances it reads.
   - **No command can violate it.** Keep it, and mark it for a Guarantor: a `Guarantor-wanted: <invariant>` trailer on this batch's commit, so the write-up gives it a Guarantor instead of a rejecting Scenario.
3. **Data.** Ask for the identity field (`identity`), then the field names of each command (`fields`) and each event (`fields`). A field the system supplies rather than the request is a mark: `clock` or `id generator` on an event, or `from the Actor` on a command for a field the issuing actor's identity or `acts_for` supplies.
4. **Lifecycle.** "Does this pass through stages? Which one comes first, which commands are allowed in each, and which event moves it on?" Use the domain's words for the stages.
   - **"No stages" is a valid answer.** The aggregate then has no `lifecycle`.
   - **An answer with stages** is written as the aggregate's `lifecycle`: its `states`; its `initial` state; `allowed_in`, the states each of its commands is allowed in, with every command of the aggregate listed; and `moves_to`, the state each event moves it to.
   - **An aggregate that already has a lifecycle on file** starts from those stages. Read them back, and ask what this feature changes. Each change is a sticky, decided like any other.
5. **Name.** "What do you call this?", in the domain's words. Then move its commands and events from `ungrouped` under the aggregate.

Write each aggregate in one batch: it carries its name, identity, responsibilities, invariants, commands, events and lifecycle in `context.yml`'s `aggregates`.

Once the aggregates are named, ask two more questions:

- **"What does this context compute, for a command or for no command?"** Each answer is a domain service, with a name, its `inputs` and its `result`, written into `domain_services`. For each one, ask which commands' decisions call it, and write its name under each such command's `calls`.
- **"Who fulfils it?"**, for each command that no aggregate claims. The answer is an aggregate of this context, or an external system, under whose `fulfils` the command goes.

Commit each batch with `Storm-step: 5 aggregates`.

**Leave when** `ungrouped` is empty; every aggregate has its responsibilities, invariants, identity and fields, its lifecycle answer and its name; the domain services are asked; and every command has one fulfiller.
