"""The dependency Gate, HAR-GATE-DEP (ADR-0031, ADR-0046): source dependencies point inward.

Every import of every source file, Fill files included, is judged from its
path and the layout (`module_imports.py`), in both context kinds, a Legacy
context behind its baseline:

- CA-DEP-01: an inner layer imports a layer further out, the domain anything
  but itself, the application an adapter, or a file of its context outside
  every layer, an entry point, a configuration or the context's own index;
- CA-DEP-02: an inner layer imports one of Node's built-in modules, the
  platform, which reaches it only through a port;
- CA-DEP-03: imports that break no other structure rule close a cycle
  between folders, the layout's components, each file's own folder: files of
  one folder, an aggregate and its Fill, may import each other, a folder and
  its subfolder are two, and an `import type` counts, a source dependency
  like any;
- CA-DEP-04: an inner layer imports a third-party package its layer's
  allowlist, Payload config, does not name (`dependency_allowlist.py`);
- CA-MAIN-01: a file inside the layers imports the composition root, which
  only an entry point outside them starts, or an adapter imports the other
  adapter layer, which only the composition root wires;
- the Gate's own row: a dynamic import or `require` whose module is computed
  is a hidden dependency no path names, so it fails closed (ADR-0054).

An import into another context is HAR-GATE-XCTX's to judge, never this
Gate's. A path alias, a tsconfig `paths` or `baseUrl` import or a `#` import,
names no path, so it reads as a package: a CA-DEP-04 hit in an inner layer,
unjudged in an adapter, until aliases are resolved (#260). Each hit carries
its import statement's lines as its hunk. A Gate of the TypeScript Stack
profile; it reads the work tree (`source_files.py`).
"""

import posixpath
from typing import TYPE_CHECKING

from payload.programs.dependency_allowlist import load_dependency_allowlist
from payload.programs.gates import cross_context
from payload.programs.gates.cycles import cycles
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.module_imports import edges
from payload.programs.gates.source_files import source_files
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript.imports import is_builtin, package_of
from payload.programs.typescript.places import ADAPTER_RANK

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.dependency_allowlist import DependencyAllowlist
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.gates.module_imports import Edge
    from payload.programs.typescript.places import Place

ROW = "HAR-GATE-DEP"
IMPORTS_OUTWARD = Rule(ROW, "imports-outward", "CA-DEP-01")
PLATFORM_MODULE = Rule(ROW, "platform-module", "CA-DEP-02")
CYCLE = Rule(ROW, "cycle", "CA-DEP-03")
THIRD_PARTY_PACKAGE = Rule(ROW, "third-party-package", "CA-DEP-04")
IMPORTS_MAIN = Rule(ROW, "imports-main", "CA-MAIN-01")
IMPORTS_ADAPTER = Rule(ROW, "imports-adapter", "CA-MAIN-01")
COMPUTED_IMPORT = Rule(ROW, "computed-import", ROW)
RULES = (
    IMPORTS_OUTWARD,
    PLATFORM_MODULE,
    CYCLE,
    THIRD_PARTY_PACKAGE,
    IMPORTS_MAIN,
    IMPORTS_ADAPTER,
    COMPUTED_IMPORT,
)

type Broken = tuple[Rule, str]
"""A rule an import breaks, and why."""


def judge(found: Sequence[Edge], allowlist: DependencyAllowlist) -> list[Hit]:
    """Return a hit per import that breaks a dependency rule, then one per import on a cycle.

    A cycle is looked for among the imports that break no other structure
    rule: one an outward or Main import closes, or an import HAR-GATE-XCTX
    holds, is that import's hit alone, and fixing it breaks the cycle.
    """
    hits = {edge: hit for edge in found if (hit := _edge_hit(edge, allowlist)) is not None}
    lawful = [edge for edge in found if edge not in hits and cross_context.edge_hit(edge) is None]
    return [*hits.values(), *_cycle_hits(lawful)]


def _edge_hit(edge: Edge, allowlist: DependencyAllowlist) -> Hit | None:
    """Return the hit on one import, if it breaks a rule; the composition root breaks none."""
    source = edge.source_place
    if source is None or source.main:
        return None
    broken = _broken(edge, source, allowlist)
    return None if broken is None else edge.hit(*broken)


def _broken(edge: Edge, source: Place, allowlist: DependencyAllowlist) -> Broken | None:
    """Return the rule an import of a placed file, of a package or of no module breaks, if any."""
    specifier = edge.found.specifier
    target = edge.target_place
    if specifier is None:
        return COMPUTED_IMPORT, "loads a computed module; no path names where it goes"
    if edge.target is not None and edge.target_context in {None, source.context}:
        return (
            _outside_broken(source, specifier)
            if target is None
            else (_layer_broken(source, target, specifier))
        )
    if edge.target is None and source.layer.inner:
        return _package_broken(source, specifier, allowlist)
    return None


def _layer_broken(source: Place, target: Place, specifier: str) -> Broken | None:
    """Return the rule an import of a file in the importer's own context breaks, if any."""
    imported = f"{source.layer} imports {target.layer} through `{specifier}`"
    if target.main:
        return IMPORTS_MAIN, f"{imported}, the composition root; nothing inside the layers does"
    if target.layer.rank > source.layer.rank:
        return IMPORTS_OUTWARD, f"{imported}; dependencies point inward"
    if target.layer.rank == ADAPTER_RANK and target.layer != source.layer:
        return IMPORTS_ADAPTER, f"{imported}; only the composition root wires adapters"
    return None


def _outside_broken(source: Place, specifier: str) -> Broken | None:
    """Return the rule an import of a file outside every layer breaks: outward, from within."""
    if not source.layer.inner:
        return None
    return IMPORTS_OUTWARD, f"{source.layer} imports `{specifier}`, which sits outside the layers"


def _package_broken(source: Place, specifier: str, allowlist: DependencyAllowlist) -> Broken | None:
    """Return the rule an inner layer's package import breaks, unless its allowlist names it."""
    if is_builtin(specifier):
        return PLATFORM_MODULE, f"{source.layer} imports Node's `{specifier}`; it needs a port"
    package = package_of(specifier)
    if allowlist.allows(source.layer, package):
        return None
    return (
        THIRD_PARTY_PACKAGE,
        f"{source.layer} imports `{package}`, which its allowlist leaves out",
    )


def _cycle_hits(found: Sequence[Edge]) -> list[Hit]:
    """Return a hit per import from one folder of a cycle into another folder of the same cycle."""
    crossing = [
        (edge, posixpath.dirname(edge.importer.path), posixpath.dirname(edge.target))
        for edge in found
        if edge.target is not None
        and posixpath.dirname(edge.importer.path) != posixpath.dirname(edge.target)
    ]
    graph: dict[str, set[str]] = {}
    for _edge, source, target in crossing:
        graph.setdefault(source, set()).add(target)
    on_cycle = cycles(graph)
    return [
        edge.hit(CYCLE, f"`{edge.found.specifier}` closes a cycle between {_listed(cycle)}")
        for edge, source, target in crossing
        if (cycle := on_cycle.get(source)) is not None and target in cycle
    ]


def _listed(cycle: frozenset[str]) -> str:
    return ", ".join(sorted(cycle))


def gate(*, allowlist: DependencyAllowlist | None = None) -> Gate:
    """Return the Gate that judges the imports at the Diff's home against `allowlist`.

    The Payload's allowlist when none is given. It reads the work tree and
    ignores the range.
    """
    allowed = load_dependency_allowlist() if allowlist is None else allowlist

    def run(diff: Diff) -> list[Hit]:
        return judge(edges(source_files(diff.home)), allowed)

    return Gate(ROW, RULES, run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.BOTH)


GATE = gate()
