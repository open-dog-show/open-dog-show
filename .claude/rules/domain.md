---
paths:
  - "src/**/domain/**/*.ts"
---

# Rules for the domain layer

Generated from the judgement set; each line's id names its row, the row its grounding.

## Gate rules

A Gate fails the Claim that breaks one of these.

- DDD-VO-01: Never declare a mutable field on a value object. Instead, mark every field readonly, and return a new value for a change.
- DDD-VO-02: Never compare value objects by reference. Instead, give the value object an equality method over its values, or make it a branded primitive.
- DDD-SVC-01: Never keep state in a domain service between calls. Instead, take everything the operation needs as arguments and return its result.
- DDD-BC-03: Never share domain code between contexts. Instead, give each context its own model, and share only a published contract.

## Review rules

- DDD-AGG-01: Code outside an aggregate holds a reference only to its root, never to a member.
- DDD-AGG-02: A reference to an aggregate's member is used only transiently; nothing outside the aggregate keeps it.
- DDD-AGG-05: The aggregate root checks every invariant, and all of them hold when a change is committed.
- DDD-AGG-06: Deleting an aggregate removes everything inside its boundary at once.
- DDD-FAC-01: Creating an aggregate is one atomic step that yields an object whose invariants already hold.
- DDD-VO-04: A value object validates itself when it is constructed, so no invalid instance exists.
- DDD-ENT-01: An entity's identity is unique and never changes after creation.
- DDD-EVT-01: Domain events are named in the past tense.
