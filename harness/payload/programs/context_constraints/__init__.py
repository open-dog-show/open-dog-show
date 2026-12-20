"""The Context model's constraints (ADR-0026, as amended): pure checks over one Context model.

Each module returns the violations of one family, each naming the tool rule it
breaks, the model file it is in relative to the context's home, and why: the
names and the namespace, the Rules and their categories, the Scenarios' data,
the actors, the fulfilment and the colour grammar, and the lifecycle.
`constraints.check` gathers them; HAR-STORM-08's Gate and the model check turn
them into hits and report lines. Nothing here reads a file.
"""
