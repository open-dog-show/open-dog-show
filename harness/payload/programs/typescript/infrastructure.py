"""The views of the in-memory fakes' templates, which the Scenario tests drive handlers through.

A repository fake keeps each aggregate's state and version, and appends every
event saved to the context's one event log in the order saved, which every
repository fake of the context shares; its own part of the log is the outbox a
Contract test reads (ADR-0021, ADR-0081). It reports a save at a stale version
as a conflict. It reads a Decision model's events from the log, across every
instance of every aggregate the model reads, counts them as the keyed slot's
version, and reports a save whose Decision model gained an event since it was
read as a conflict too (ADR-0064); it never rejects a save. A controlling fake returns
exactly what the Scenario's Given fixed and fails loudly when the Given fixed
too few, so a Scenario whose Given fixed none is handed one reading its Then
never shows (#369); a recording fake keeps every command it is asked to fulfil,
for the Then to compare. A read model's store applies the Given's events
through the generated projection and answers its rows.
"""

from typing import TYPE_CHECKING

from payload.programs.generator.plan import FileKind
from payload.programs.names import pascal
from payload.programs.typescript.domain import read_aggregates

if TYPE_CHECKING:
    from payload.programs.typescript.rendering import Rendering, View


def repository_fake(element: str, rendering: Rendering) -> View:
    """The in-memory fake of an aggregate's repository port, on the context's event log.

    Its Decision models read the events of `subjects`: its own aggregate's, then
    each other aggregate's some Decision model of it reads, as their predicate takes.
    """
    root = rendering.aggregate(element)
    return {
        "root": root,
        "decision_models": root.decision_models,
        "subjects": [root.name, *read_aggregates(rendering.model, root)],
        "imports": {
            "actors": rendering.imports(FileKind.ACTORS),
            "aggregate": rendering.imports(FileKind.AGGREGATE, root.name),
            "event_log": rendering.imports(FileKind.EVENT_LOG_FAKE, rendering.model.context),
            "repository_port": rendering.imports(FileKind.REPOSITORY_PORT, root.name),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }


def event_log_fake(element: str, rendering: Rendering) -> View:
    """The context's one event log in memory, which every repository fake appends to."""
    del element
    return {
        "aggregates": [
            {
                "name": aggregate.name,
                "event": f"{pascal(aggregate.name)}Event",
                "path": rendering.imports(FileKind.AGGREGATE, aggregate.name),
            }
            for aggregate in rendering.model.aggregates
        ]
    }


def controlling_fake(element: str, rendering: Rendering) -> View:
    """The fake of a controlling port: it returns the readings a Given fixed, in order."""
    port = rendering.imports(FileKind.CONTROLLING_PORT, element)
    return {"element": element, "imports": {"controlling_port": port}}


def recording_fake(element: str, rendering: Rendering) -> View:
    """The fake of a recording port: it keeps each command it is asked to fulfil, in order."""
    port = rendering.imports(FileKind.RECORDING_PORT, element)
    return {"element": element, "imports": {"recording_port": port}}


def read_model_fake(element: str, rendering: Rendering) -> View:
    """The in-memory store of a read model: the Given's events through its projection."""
    return {
        "read_model": rendering.read_model(element),
        "imports": {
            "actors": rendering.imports(FileKind.ACTORS),
            "read_model": rendering.imports(FileKind.READ_MODEL, element),
            "store": rendering.imports(FileKind.READ_MODEL_STORE, element),
        },
    }
