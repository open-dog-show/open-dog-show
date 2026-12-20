"""The board view (ADR-0041, ADR-0052): a storm's board as a generated, read-only HTML page.

`board.py` lays a Context model's board out as flows grouped by aggregate,
`timeline.py` lays a Big Picture board out as events in swimlane rows,
`pages.py` renders either view to its page, and `program.py` reads the model
or the board file and writes the page at its command line.
"""
