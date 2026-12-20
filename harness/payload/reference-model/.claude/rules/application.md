---
paths:
  - "src/**/application/**/*.ts"
---

# Rules for the application layer

Generated from the judgement set; each line's id names its row, the row its grounding.

## Review rules

- DDD-AGG-08: One transaction commits a change to one aggregate.
- DDD-AGG-11: A rule across aggregates is made consistent eventually, by a policy reacting to an event, never in the same transaction.
- DDD-ES-01: Every reactive policy the model names is implemented.
- HEX-VAL-01: The input model admits only valid input, so a use case never receives input it must re-check.
- EAA-IDM-01: Each record is loaded into memory once per business transaction.
