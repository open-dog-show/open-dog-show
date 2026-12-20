"""The Ticket review (ADR-0030, ADR-0046, ADR-0047): three Review classes over assembled prompts.

`diff.py` reads the Diff into files and hunks, `rule_lines.py` the quotable
Rule lines whose `paths:` match it, `glossary.py` the glossary terms it uses,
`dispositions.py` each script-fed kind's named dispositions, and `sources.py`
reads them all from the committed tree into the `inputs.py` values the
prompt assembler, `prompts.py`, renders from alone. `answers.py` reads what a
reviewer or a Verifier answered, `findings.py` holds a Finding and its
Failure identity, `reviewing.py` runs the classes and the Verifier on their
Model assignments, `records.py` writes the per-Finding record, `disposed.py`
the entries of the dispositions file the closure Gate reads
(`dispositions_file.py`), `program.py` is the review at
its command line, and `ci.py` the review job's run of it in CI.
"""
