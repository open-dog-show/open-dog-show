The `inputs` are the violations the Scenarios name for this value beyond those its base primitive reports itself: the base's own refusals, such as `must be a whole number` or `must be a date that exists`, are taken out, since the constructor makes them before any constraint. So a Rule the evidence names with none of its violations among the inputs asks nothing of this value's declaration: its violations are the base's own, or, for an attribute, another attribute's. Declare nothing for it, no constraint and no `validate`. Declare a constraint or name a `validate` Rule only for a violation the inputs hold.

A declared constraint answers a violation only in its own words. The Input gate reports each constraint's violation in this text, its bound written in:

- `min_length` reports `must be at least <min_length> characters long`, or `1 character` for a bound of one.
- `max_length` reports `must be at most <max_length> characters long`, or `1 character` for a bound of one.
- `pattern` reports `must match <pattern>`.
- `minimum` reports `must be at least <minimum>`.
- `maximum` reports `must be at most <maximum>`.
- `one_of` reports `must be one of <option>, <option>`, its options joined by a comma and a space.

So a constraint fits a violation only when its Scenario names exactly that text. Any other violation is a `validate` Rule's: name under `validate` the Rule whose Scenario names it, and its Fill returns the Scenario's text. A constraint that means the same in other words, such as a `pattern` of `.*\S.*` for `must not be blank`, reports `must match .*\S.*`, and the Scenario fails. A choice that leaves a violation of the inputs answered by neither is refused.

When the value is a list, its options are only `min_length`, `max_length` and `validate`: a list declares how many items it holds and nothing else. `min_length` reports `must hold at least <min_length> items`, or `1 item`, and `max_length` reports `must hold at most <max_length> items`. Declare `min_length: 1` when a Rule says the list is never empty, and a bound only when a Rule states one. A list may be empty when nothing says otherwise. A rule over its items, such as no two alike, is a `validate` Rule's or its service's Fill's, not a declared constraint's; each item's own checks are its item type's.
