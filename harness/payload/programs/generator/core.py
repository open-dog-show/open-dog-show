"""The Generator core's generation: plan, render through the Emitter, run the tests, finish, hash.

`generate` writes nothing: it takes the models and the stack the stack key
picks, and returns the bytes of every generated file and of every region's
scaffold. Only the stack runs processes: the Emitter's formatter, and the
Stack profile's run that shows which regions each Scenario test executes,
from which the Region manifest's served lists are computed (ADR-0043).
`generate_twice` proves the output deterministic. `write_tree` is the shell:
it overwrites every generated file and writes a scaffold only where no Fill
file exists, so the generator never edits a Fill file (ADR-0033).
"""

import hashlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol, cast

from payload.programs.files import write_bytes, yaml_text
from payload.programs.generator.constraints import refuse_broken
from payload.programs.generator.openapi import wire_declaration
from payload.programs.generator.plan import build_plan, declared_edges, serve
from payload.programs.generator.resolve import resolve
from payload.programs.generator.rule_files import rule_files
from payload.programs.generator.unemitted import refuse_unemitted
from payload.programs.generator.wire import refuse_unrouted
from payload.programs.schemas import Definition, validate
from payload.programs.wire_mapping import WireMapping

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.code_model import CodeModel
    from payload.programs.context_model import ContextModel
    from payload.programs.generator.plan import FilePlan, PlannedFile, PlannedRegion
    from payload.programs.judgement_set.model import CatalogueRow, Scope

MANIFEST = "region-manifest.yml"
MANIFEST_SCHEMA = Definition("region-manifest.schema.json", "manifest")


@dataclass(frozen=True)
class GenerationInput:
    """What one context's generation reads: its two models, its Wire mapping and the catalogue.

    The Context model gives the Scenarios; the Wire mapping is the empty one for
    a context that exposes nothing. The catalogue is the judgement set's rows
    whose Rule lines the rule files hold; with none, no rule file is written.
    """

    code_model: CodeModel
    context_model: ContextModel
    wire_mapping: WireMapping = field(default_factory=WireMapping)
    catalogue: tuple[CatalogueRow, ...] = ()


@dataclass(frozen=True)
class RenderInputs:
    """What the Emitter renders a generated file from, once every scaffold is hashed."""

    generation: GenerationInput
    plan: FilePlan
    scaffold_hashes: Mapping[str, str]


class Formatter(Protocol):
    """A stack's pinned formatter: formats whole files, keyed by path, and returns them.

    The Emitter finishes every file with it; a Self-test Stand-in may take its place.
    """

    def format(self, files: Mapping[str, str]) -> dict[str, str]:
        """Return every file formatted, keyed by the same paths."""
        ...


class Emitter(Protocol):
    """One stack's second stage: paths, rendering and the finishing step; it judges nothing."""

    def path(self, file: PlannedFile) -> str:
        """Return the generated file's path, relative to the context's home."""
        ...

    def fill_path(self, region: PlannedRegion) -> str:
        """Return the region's Fill file path, relative to the context's home."""
        ...

    def scaffold(self, region: PlannedRegion) -> str:
        """Return the unfinished text of the region's scaffold."""
        ...

    def probe(self, region: PlannedRegion) -> str:
        """Return the unfinished text of the region's probe for the served-list run."""
        ...

    def render(self, file: PlannedFile, inputs: RenderInputs) -> str:
        """Return the unfinished text of one generated file."""
        ...

    def scope_paths(self, scope: Scope) -> tuple[str, ...]:
        """Return the globs, relative to the context's home, of the files a rule scope covers."""
        ...

    def finish(self, files: Mapping[str, str]) -> dict[str, bytes]:
        """Return each file, keyed by path, with the target's header and then formatted."""
        ...


class StackProfile(Protocol):
    """The stack's commands the core calls (ADR-0048): it runs tests and reports, judging none."""

    def executed_files(
        self, tree: Mapping[str, bytes], tests: Sequence[str]
    ) -> dict[str, frozenset[str]]:
        """Run each test file of `tree` alone; return, per test file, every file it ran code of."""
        ...

    def type_checks(self, tree: Mapping[str, bytes]) -> bool:
        """Type-check `tree` whole; whether it passes."""
        ...

    def failing_tests(self, tree: Mapping[str, bytes], tests: Sequence[str]) -> frozenset[str]:
        """Run the test files `tests` of `tree` once; return each one that did not pass."""
        ...


@dataclass(frozen=True)
class GeneratorStack:
    """What the target's stack key picks for the core: the Emitter and the Stack profile."""

    emitter: Emitter
    profile: StackProfile


@dataclass(frozen=True)
class GeneratedTree:
    """Every generated file's finished bytes, and every region's scaffold, keyed by path.

    `tests` names the Slice of each Scenario test file, keyed by its path.
    """

    generated: Mapping[str, bytes]
    scaffolds: Mapping[str, bytes]
    tests: Mapping[str, str]


class NondeterministicError(Exception):
    """Two generations from the same models differ; the message names each differing file."""


def scaffold_hash(content: bytes) -> str:
    """Return the hash the Region manifest records for a scaffold, over LF-normalised bytes."""
    return "sha256:" + hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def generate(generation: GenerationInput, stack: GeneratorStack) -> GeneratedTree:
    """Return the finished generated files and scaffolds of one context.

    Every name the Code model cites is resolved first (ADR-0048), so a dangling
    one fails here and never reaches a template; a model that breaks one of its
    constraints is refused, as is a Wire mapping that leaves an exposed element
    without a route, and a construct no Emitter renders yet is refused
    by name rather than dropped. Scaffolds are finished and
    hashed before the files, because the Scenario tests and the manifest carry
    each scaffold's hash; the files are rendered once the tests' run has shown
    which regions serve which Slice. The wire declaration and the rule files
    are the core's own documents beside the manifest, which lists them with the
    generated files.

    Raises:
        UnresolvedNameError: the Code model names something nothing declares.
        ModelConstraintError: the Code model breaks one of its constraints.
        WireMappingError: the Wire mapping leaves an exposed element without a route.
        UnemittedConstructError: the Code model holds a construct no Emitter renders yet.
        UnservedRegionError: a region no Scenario test executes.
        ModelInvalidError: the Region manifest misfits its schema, a generator bug.
    """
    resolve(generation)
    refuse_broken(generation)
    refuse_unrouted(generation)
    refuse_unemitted(generation.code_model)
    emitter = stack.emitter
    unserved = build_plan(generation.code_model)
    scaffolds = emitter.finish(
        {emitter.fill_path(r): emitter.scaffold(r) for r in unserved.regions}
    )
    hashes = {r.name: scaffold_hash(scaffolds[emitter.fill_path(r)]) for r in unserved.regions}
    plan = serving_by_run(RenderInputs(generation, unserved, hashes), stack)
    documents = {
        **{path: yaml_text(d) for path, d in wire_declaration(generation).items()},
        **rule_files(generation.catalogue, emitter),
    }
    manifest = with_core_documents(manifest_document(plan, emitter, hashes), documents)
    validate(manifest, MANIFEST_SCHEMA, MANIFEST)
    code = rendered(RenderInputs(generation, plan, hashes), emitter)
    finished = emitter.finish({**code, **documents, MANIFEST: yaml_text(manifest)})
    return GeneratedTree(finished, scaffolds, scenario_tests(plan, emitter))


def scenario_tests(plan: FilePlan, emitter: Emitter) -> dict[str, str]:
    """Return the Slice of each Scenario test file, keyed by its path."""
    return {emitter.path(file): file.element for file in plan.test_files}


def rendered(inputs: RenderInputs, emitter: Emitter) -> dict[str, str]:
    """Return the unfinished text of every planned file, keyed by its path."""
    return {emitter.path(file): emitter.render(file, inputs) for file in inputs.plan.files}


def serving_by_run(inputs: RenderInputs, stack: GeneratorStack) -> FilePlan:
    """Return the plan with each region serving every Slice whose Scenario tests executed it.

    A domain service's region also serves each command Slice whose `services`
    name it, the edge the Code model declares (`declared_edges`). The tests run
    over the finished shell rendered while no region serves any Slice, so none
    skips itself, and with every Fill file at its probe, so what they execute
    follows from the models alone and never from a hand Fill: regenerating over
    a filled tree computes the same lists. A probe is the region's scaffold,
    except where the scaffold's throw would stop a test before a later region:
    a validate region's probe admits every value, so the run reaches the decide
    region behind the Input gate.
    """
    emitter = stack.emitter
    probes = {emitter.fill_path(region): emitter.probe(region) for region in inputs.plan.regions}
    tree = emitter.finish({**rendered(inputs, emitter), **probes})
    slices = scenario_tests(inputs.plan, emitter)
    regions = {emitter.fill_path(region): region.name for region in inputs.plan.regions}
    ran = stack.profile.executed_files(tree, sorted(slices))
    declared = declared_edges(inputs.generation.code_model)
    executed = {
        slice_: {regions[path] for path in ran.get(test, ()) if path in regions}
        | declared.get(slice_, frozenset())
        for test, slice_ in slices.items()
    }
    return serve(inputs.plan, executed)


def manifest_document(
    plan: FilePlan, emitter: Emitter, hashes: Mapping[str, str]
) -> dict[str, object]:
    """Return the Region manifest: every generated file, and every region with its Fill file."""
    return {
        "context": plan.context,
        "generated": sorted(emitter.path(file) for file in plan.files),
        "regions": [
            {
                "name": region.name,
                "home": region.home.value,
                "element": region.element,
                "fill": emitter.fill_path(region),
                "scaffold_hash": hashes[region.name],
                "serves": list(region.serves),
            }
            for region in plan.regions
        ],
    }


def with_core_documents(manifest: dict[str, object], documents: Iterable[str]) -> dict[str, object]:
    """Return the manifest with the core's own documents among its generated files, sorted."""
    generated = cast("list[str]", manifest["generated"])
    return {**manifest, "generated": sorted([*generated, *documents])}


def generate_twice(generation: GenerationInput, stack: GeneratorStack) -> GeneratedTree:
    """Generate twice and return the tree, once both runs emitted the same bytes (ADR-0048).

    Raises:
        NondeterministicError: the runs differ, naming every file that does.
    """
    first = generate(generation, stack)
    paths = differing(first, generate(generation, stack))
    if paths:
        msg = "two generations from the same models differ in:\n" + "\n".join(paths)
        raise NondeterministicError(msg)
    return first


def differing(first: GeneratedTree, second: GeneratedTree) -> list[str]:
    """Return every path whose bytes differ between the trees, or that only one holds, sorted."""
    paths = []
    for one, other in ((first.generated, second.generated), (first.scaffolds, second.scaffolds)):
        paths += [path for path in one.keys() | other.keys() if one.get(path) != other.get(path)]
    return sorted(paths)


def write_tree(home: Path, tree: GeneratedTree) -> tuple[str, ...]:
    """Write `tree` at the context's home; return the paths of the scaffolds it created."""
    for path, content in sorted(tree.generated.items()):
        write_bytes(home / path, content)
    created = tuple(path for path in sorted(tree.scaffolds) if not (home / path).exists())
    for path in created:
        write_bytes(home / path, tree.scaffolds[path])
    return created
