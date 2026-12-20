"""The Fit check (ADR-0052, ADR-0077): the capability list set against the context map, twice.

It runs as charting's last act and again, signals only, before the map closes.

`map_body.py` reads the map's What list and writes a ruling back, `context_map.py`
reads the context names off `CONTEXT-MAP.md`, `items.py` holds what the human
rules and computes the signals, `proposals.py` asks for the whole-map
proposals, `rulings.py` turns the rulings into the Decisions-so-far line and
the decision tickets, and `program.py` runs the check and records the rulings
at its command line.
"""
