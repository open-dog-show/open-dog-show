A base primitive is a check as well as a type: the value type's constructor refuses a value its base cannot hold, before any declared constraint, and the Input gate reports the base's own violation first. Each base refuses this, with this text:

- `text` holds any text and refuses nothing of its own.
- `integer` refuses a number with a fraction: `must be a whole number`.
- `decimal` refuses a value that is no finite number: `must be a number`.
- `boolean` holds `true` or `false`, and declares no constraints.
- `date` refuses a text not written `YYYY-MM-DD`: `must be a date written YYYY-MM-DD`; then, only when the form holds, a day the calendar lacks, such as `2026-02-30`: `must be a date that exists`.
- `timestamp` is not generated yet: the generator refuses a value type on it.

The options already leave out a base that would refuse an example in other words than its Scenario expects. An example counts for a base when the base holds it, or when the base takes it in, `integer` a number and `date` any text, and every Scenario showing it refuses it as invalid input naming one of that base's own violations first. So `2026-1-5` refused with `must be a date written YYYY-MM-DD` keeps `date` an option, while a day the calendar lacks refused with any other violation, such as `must be a weekday`, leaves only `text`: the date base would refuse it first with its own.

Choose the base whose meaning the Rules give the field, not only one the examples fit: a count is an `integer`, though `decimal` reads it too, and a day is a `date`. A number base fits a value the Rules add, compare or count with; a code, a reference or a label made of digits, such as a room number `012`, stays `text`, since a number would lose its leading zero. A Rule whose every violation the base reports is held by the base and needs no `validate` of its own.
