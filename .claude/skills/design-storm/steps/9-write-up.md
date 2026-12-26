# Step 9: The write-up

The write-up turns the complete board into Slices, proposed from board material only, one Slice at a time and in small batches.

## The Slices

A Slice is one element with its behaviour: a command of an aggregate, a read model, a policy, or a domain service. A command an external system fulfils has no Slice of its own: the policy that issues it carries the call in its Scenarios. Each Slice is one file, `context-model/slices/<the element's name in kebab case>.yml`, whose `slice` is the element's name.

Take the Slices in baseline-path order, grouped by aggregate, with the branches' Slices after the path's. Each Slice gets three kinds of batch.

### 1. Stories

One story per actor who triggers the Slice, in the five-Ws form: who, when and where, from the actor stickies and the framing; what they want; and why. Write them under `stories`. A policy's or a domain service's Slice has no actor, so its story is about the actor whose goal it serves.

### 2. Rules

Propose the Slice's Rules in one batch, each with a `name`, a `category` and, except for an invariant Rule, a `statement`:

- **happy path**: the command's usual outcome, from the Slice's outcome event;
- **alternative path**: a rarer outcome the domain names as an event of its own, from the Slice's other outcome events;
- **validation**: a condition on this request alone, from the command's fields and the actor role that may issue it;
- **invariant**: one Rule for each invariant of the aggregate that this command can violate, naming it under `invariant` instead of restating it;
- **policy**: the one reaction of a policy's Slice.

A domain service's Slice has happy and alternative path Rules only. For an invariant marked `Guarantor-wanted` at step 5, the Rule carries a `guarantor` instead of a rejecting Scenario: its `kind` is `declared constraint`, `Code-model constraint`, `enforcement check` or `illustrated only`, with a `detail` sentence.

An invariant Rule that only the aggregate's lifecycle refuses, because the command is not allowed in the state its Given leaves the aggregate in, has no rejection of its own: the lifecycle's refusal is the aggregate's. Such a Rule carries a `guarantor` of kind `Code-model constraint` whose `detail` names the lifecycle, such as "Room's lifecycle allows Change capacity only while the room is bookable.", and keeps its Scenario as the illustration.

### 3. Scenarios, one batch per Rule

Propose the Rule's Scenarios, each with a title and all of its data:

- **The title** reads `The one where …`, naming the example in the domain's words.
- **The Given** holds past events with their data. It also holds a fixed `the clock reads` wherever a Then depends on the time, `the next ids are` wherever a Then carries a new id, and `the inputs are` for a domain service.
- **The When** is the command, with its actor and data. A read model's Scenario names its `reader` instead, and a domain service's names the `service`.
- **The Then** is one of: the events recorded with their data; a rejection with its reason; the command a policy issues, or `nothing`; a read model's rows; or a domain service's result.

A datum is text as the outside writes it, a value's attributes by name, or a YAML list of values in order, such as the layouts a service ranks. A field is a list in every Scenario that gives it or in none, and a list inside a list is named by an attribute of a value, each layout with its `positions`; the model check reports either.

An invariant Rule holds at least one rejecting Scenario where its command can violate it. Without a Guarantor, its rejecting Scenarios give one reason, the lifecycle's refusal counting as one: a second reason is a second Rule, and an existence reason such as `No such room` is a Rule of its own, such as "Only a registered room is booked". The model check in strict mode reports an invariant Rule with several reasons, or one only the lifecycle refuses without its Guarantor. A validation Rule's rejections give the reason `Invalid input`, with the field and what it must be as data.

## The context-level batches

After the last Slice, three batches follow:

1. **The external systems' lists.** For each external system, its `fulfils`, `triggers` and `issues` lists are checked again against the Slices.
2. **The advisory rules.** A rule the domain states but nothing should enforce goes into `context.yml`'s `advisory`, with the Spec it belongs to and the rule as one sentence.
3. **The new terms.** Each word the storm used that the context's `CONTEXT.md` lacks goes to `/domain-modeling` in one batch, which writes `CONTEXT.md` on this branch, so that the terms ride in the same pull request.

Commit every write-up batch with `Storm-step: 9 write-up`.

**Leave when** every Slice of the feature has its stories, its Rules and the Scenarios of each Rule, and the three context-level batches are decided.
