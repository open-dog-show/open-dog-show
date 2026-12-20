"""The view of a read model's template: its rows, its projection, its store port and its query.

A read model's row is plain data, projected from each source event by its
declared mapping: a source that sets every field adds the row its key names,
or replaces it in its place (ADR-0024); one that sets only some sets those on
the row its key names and leaves the rest as they were, and leaves the rows as
they were when no row has that key (#390). A read model with a Filled
projection then hands its projection Fill the event and the rows the key
fields its event carries select, once the mapping is applied: one row when it
carries the whole key, every row it shares the carried fields with when it
carries only part. The Fill returns the rows to stand in their place, where
the first of them was or after the rows when none was (ADR-0080). A source
that maps only fields of the key applies no mapping and is there for the Fill
alone. The Fill is called one way inside the crash wrapper, and a row it
returns that those key fields do not select is a generated assertion's crash,
since the key is the mapping's to name. Its store is a port in
`application/ports/` its query reads, receiving the Actor opaquely; the port
declares the row, the data it hands back, so it never imports its use case and
no folder cycle runs between them (CA-DEP-03), and the query gates the Actor
against the read model's readers with the not-authorised rejection the command
handlers use (ADR-0042). The query is a use case of its own in the application
layer. The Generator core refuses a read model with no reader, a source that
maps part of the key beside other fields and, with no Filled projection, a
source that maps only fields of the key and a read model no source sets every
field of, before anything renders.
"""

import json
from typing import TYPE_CHECKING

from payload.programs.generator.plan import FileKind, PlannedRegion, RegionHome
from payload.programs.names import pascal
from payload.programs.typescript.domain import equality, equality_function
from payload.programs.typescript.layout import fill_path, import_path
from payload.programs.typescript.primitives import ts_object

if TYPE_CHECKING:
    from payload.programs.code_model import CodeModel, ReadModel, ReadModelSource
    from payload.programs.typescript.rendering import Rendering, View

# The template's helpers a source's mapping is applied by: a whole row, or some fields.
UPSERTED = "upserted"
UPDATED = "updated"


def read_model(element: str, rendering: Rendering) -> View:
    """A read model: its row, its projection by key, its store port and its gated query."""
    found = rendering.read_model(element)
    model = rendering.model
    types = {f.field: f.type for f in found.fields}
    named = (equality_function(model, types[key]) for key in found.key)
    cases = [_case(model, found, source) for source in found.sources]
    return {
        "read_model": found,
        "sources": [pascal(source.event) for source in found.sources],
        "cases": cases,
        "upserts": any(case["applied_by"] == UPSERTED for case in cases),
        "updates": any(case["applied_by"] == UPDATED for case in cases),
        "key_names": " | ".join(json.dumps(key) for key in found.key),
        "same_key": _same_key(model, found, ("held", "row")),
        "projection": _projection(found, rendering),
        "not_read": " && ".join(f"actor.actor !== {json.dumps(r)}" for r in found.readers),
        "equalities": sorted({name for name in named if name is not None}),
        "imports": {
            "actor_input": rendering.imports(FileKind.ACTOR_INPUT),
            "crash": rendering.imports(FileKind.CRASH),
            "deep_readonly": rendering.imports(FileKind.DEEP_READONLY),
            "events": rendering.event_imports(source.event for source in found.sources),
            "store": rendering.imports(FileKind.READ_MODEL_STORE, found.name),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }


def _case(model: CodeModel, found: ReadModel, source: ReadModelSource) -> dict[str, object]:
    """One source's case: the row its mapping applies, if any, and the rows its event selects."""
    applied_by = _applied_by(found, source)
    return {
        "type": pascal(source.event),
        "applied_by": applied_by,
        "row": None
        if applied_by is None
        else ts_object(
            (f.field, f"event.{source.mapping[f.field]}")
            for f in found.fields
            if f.field in source.mapping
        ),
        "selects": _selects(model, found, source),
    }


def _selects(model: CodeModel, found: ReadModel, source: ReadModelSource) -> str:
    """Return the test that a row is one the source's event selects: by each key field it maps."""
    types = {f.field: f.type for f in found.fields}
    tests = [
        equality(model, types[key], (f"row.{key}", f"event.{source.mapping[key]}"))
        for key in found.key
        if key in source.mapping
    ]
    return f"(row) => {' && '.join(tests)}" if tests else "() => true"


def _applied_by(found: ReadModel, source: ReadModelSource) -> str | None:
    """How a source's mapping is applied: a whole row upserted, some fields updated, or none.

    On a read model with a Filled projection, a source that maps only fields of
    the key sets nothing, so applies no mapping. On any other the Generator core
    refuses such a source before anything renders.
    """
    mapped = frozenset(source.mapping)
    if mapped == frozenset(f.field for f in found.fields):
        return UPSERTED
    if found.project is not None and mapped <= frozenset(found.key):
        return None
    return UPDATED


def _same_key(model: CodeModel, found: ReadModel, sides: tuple[str, str]) -> str:
    """Return the test that the two sides, rows of `found`, have the same key."""
    types = {f.field: f.type for f in found.fields}
    left, right = sides
    return " && ".join(
        equality(model, types[key], (f"{left}.{key}", f"{right}.{key}")) for key in found.key
    )


def _projection(found: ReadModel, rendering: Rendering) -> dict[str, str] | None:
    """The Filled projection's region and Fill file; None when it has none."""
    if found.project is None:
        return None
    region = PlannedRegion(RegionHome.PROJECT, found.name, None)
    return {"region": region.name, "fill": import_path(rendering.path, fill_path(region))}


def read_model_store(element: str, rendering: Rendering) -> View:
    """A read model's store port: its row, which the port owns, and the query that reads them."""
    found = rendering.read_model(element)
    return {
        "read_model": found,
        "value_types": sorted({field.type for field in found.fields}),
        "imports": {
            "actors": rendering.imports(FileKind.ACTORS),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }
