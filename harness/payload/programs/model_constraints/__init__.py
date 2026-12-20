"""The Code model's constraints (ADR-0024, as amended): pure checks over the two models.

Each module returns the violations of one family, each naming the tool rule it
breaks, the model file it is in and why; the Gates in `payload/programs/gates/`
turn them into hits under their rows. Nothing here reads a file.
"""
