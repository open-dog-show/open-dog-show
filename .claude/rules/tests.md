---
paths:
  - "tests/**/*.ts"
---

# Rules for tests

Generated from the judgement set; each line's id names its row, the row its grounding.

## Gate rules

A Gate fails the Claim that breaks one of these.

- CC-TST-03: Never let a test depend on another test's state or order. Instead, build every fixture inside the test that uses it.
