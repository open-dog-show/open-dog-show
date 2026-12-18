"""The headless runner (ADR-0047): a step nobody talks to runs as `claude -p`, checked on its model.

`claude.py` holds the one port a model call crosses and its `claude -p`
adapter, `result.py` reads what the call answered, `step.py` runs one step on
its model and halts on another, and `program.py` runs a Model assignment's
step at its command line.
"""
