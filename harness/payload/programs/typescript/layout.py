"""Where the TypeScript Emitter puts each planned file: the canonical layer-first layout.

The Emitter owns path spelling (ADR-0048): kebab-case file names, the Fill file
suffix `.decide.ts` beside its aggregate, `.validate.ts` beside the value types,
`.service.ts` beside its domain service in `domain/service/` and `.project.ts`
beside its read model's query, tests mirroring `src/` under `tests/`,
the fakes of controlling ports in `infrastructure/controlling/` (a fixed clock
or id generator is neither persistence nor messaging, so no default folder of
the placement layout fits it) and of recording ports in
`infrastructure/recording/` beside them (a recording fake stands in for the
external system's adapter in `external/`, so it is no adapter of its own),
every id type and value type in one context-wide
`model/value-types.ts` rather than per aggregate (the Code model declares them
per context, ADR-0024, and an actor's identity belongs to no aggregate), and
imports spelled with an explicit `.js` extension as `NodeNext` requires.

A repository's Contract test mirrors what it holds: the Contract's cases, a
module every half imports, beside the port's path under `tests/`, and the
fake's half beside the fake's. A file holding a Contract test names `.contract.`,
and a half run against a real adapter ends `.integration.test.ts`, so the unit
suite leaves it to the integration suite (`profile.py`).

A policy and a read model's query are use cases, each in its own
`application/<element>/` folder like a command's handler: a policy is "another
handler behind a subscription adapter" (ADR-0024), and an exposed read model's
query is asked by its readers (ADR-0042). The outgoing port to an external
system sits with the other ports in `application/ports/`, as does a read
model's store port, and the store's in-memory fake sits with the repository
fakes in `persistence/inmemory/`, as does the event log they all append to.

The Fetch-standard inbound adapter is the placement layout's HTTP interface:
one controller per exposed command and read model in
`interfaces/http/controllers/`, and the helpers they share beside them in
`interfaces/http/`. The composition root that mounts them is hand-written in
`infrastructure/di/`, the one place a framework is named (ADR-0048).
"""

import posixpath
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.generator.plan import FileKind, RegionHome
from payload.programs.judgement_set.model import Scope
from payload.programs.names import kebab

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.generator.plan import PlannedFile, PlannedRegion

DOMAIN = "src/domain"
MODEL = f"{DOMAIN}/model"
SERVICE = f"{DOMAIN}/service"
IN_MEMORY = "src/infrastructure/persistence/inmemory"
HTTP = "src/interfaces/http"
# Every file holding a Contract test names the mark, both halves; a real adapter's half ends
# with the integration suffix, which the unit suite leaves to the integration suite.
CONTRACT_MARK = ".contract."
INTEGRATION_SUFFIX = ".integration.test.ts"
# A Journey test runs against a started instance, never in the unit suite (ADR-0022).
JOURNEY_SUFFIX = ".journey.test.ts"
# Every Scenario test file ends with the suffix, whichever Slice kind it tests.
SCENARIO_SUFFIX = ".scenarios.test.ts"

_CONTEXT_FILES = {
    FileKind.VALUE_TYPES: f"{MODEL}/value-types.ts",
    FileKind.ACTORS: f"{MODEL}/actors.ts",
    FileKind.DECISION: f"{DOMAIN}/shared/decision.ts",
    FileKind.DEEP_READONLY: f"{DOMAIN}/shared/deep-readonly.ts",
    FileKind.REGION_UNFILLED: f"{DOMAIN}/shared/region-unfilled.ts",
    FileKind.CRASH: f"{DOMAIN}/shared/crash.ts",
    FileKind.ACTOR_INPUT: "src/application/dto/actor-input.ts",
    FileKind.SCAFFOLD_CHECK: "tests/support/scaffold.ts",
    FileKind.EVENT_LOG_FAKE: f"{IN_MEMORY}/in-memory-event-log.ts",
    FileKind.HTTP_WIRE: f"{HTTP}/wire.ts",
}


def path_of(kind: FileKind, element: str) -> str:
    """Return the path of the generated file of `kind` for `element`."""
    if kind in _CONTEXT_FILES:
        return _CONTEXT_FILES[kind]
    slug = kebab(element)
    element_files = {
        FileKind.AGGREGATE: f"{MODEL}/{slug}/{slug}.ts",
        FileKind.REPOSITORY_PORT: f"{MODEL}/{slug}/{slug}-repository.ts",
        FileKind.REPOSITORY_FAKE: f"{IN_MEMORY}/in-memory-{slug}-repository.ts",
        FileKind.REPOSITORY_CONTRACT: f"tests/domain/model/{slug}/{slug}-repository.contract.ts",
        FileKind.FAKE_CONTRACT_TESTS: (
            f"tests/infrastructure/persistence/inmemory/in-memory-{slug}-repository.contract.test.ts"
        ),
        FileKind.CONTROLLING_PORT: f"src/application/ports/{slug}.ts",
        FileKind.CONTROLLING_FAKE: f"src/infrastructure/controlling/fixed-{slug}.ts",
        FileKind.RECORDING_PORT: f"src/application/ports/{slug}.ts",
        FileKind.RECORDING_FAKE: f"src/infrastructure/recording/recording-{slug}.ts",
        FileKind.COMMAND_HANDLER: f"src/application/{slug}/{slug}.ts",
        FileKind.POLICY: f"src/application/{slug}/{slug}.ts",
        FileKind.READ_MODEL: f"src/application/{slug}/{slug}.ts",
        FileKind.READ_MODEL_STORE: f"src/application/ports/{slug}-store.ts",
        FileKind.READ_MODEL_FAKE: f"{IN_MEMORY}/in-memory-{slug}.ts",
        FileKind.DOMAIN_SERVICE: f"{SERVICE}/{slug}.ts",
        FileKind.COMMAND_CONTROLLER: f"{HTTP}/controllers/{slug}.ts",
        FileKind.READ_MODEL_CONTROLLER: f"{HTTP}/controllers/{slug}.ts",
        FileKind.SCENARIO_TESTS: f"tests/application/{slug}/{slug}{SCENARIO_SUFFIX}",
        FileKind.POLICY_TESTS: f"tests/application/{slug}/{slug}{SCENARIO_SUFFIX}",
        FileKind.READ_MODEL_TESTS: f"tests/application/{slug}/{slug}{SCENARIO_SUFFIX}",
        FileKind.SERVICE_TESTS: f"tests/domain/service/{slug}{SCENARIO_SUFFIX}",
    }
    return element_files[kind]


def file_path(file: PlannedFile) -> str:
    """Return the path of a planned file."""
    return path_of(file.kind, file.element)


def fill_path(region: PlannedRegion) -> str:
    """Return a region's Fill file path: named by its element, suffixed by its home.

    A decide Fill sits beside its aggregate; a validate Fill beside the
    context-wide value types, since a value type belongs to no aggregate; a
    domain service's beside the service's generated file; and a projection's
    beside its read model's, which declares its type.
    """
    folders = {
        RegionHome.VALIDATE: MODEL,
        RegionHome.SERVICE: SERVICE,
        RegionHome.DECIDE: f"{MODEL}/{kebab(region.aggregate or '')}",
        RegionHome.PROJECT: posixpath.dirname(path_of(FileKind.READ_MODEL, region.element)),
    }
    return f"{folders[region.home]}/{kebab(region.element)}.{region.home.value}.ts"


# A layer folder sits at any depth under `src/`, so one glob covers a layer-first
# tree and a context-first one alike.
_DOMAIN_FILES = "src/**/domain/**/*.ts"
_APPLICATION_FILES = "src/**/application/**/*.ts"
_SCOPES: Mapping[Scope, tuple[str, ...]] = MappingProxyType(
    {
        Scope.DOMAIN: (_DOMAIN_FILES,),
        Scope.APPLICATION: (_APPLICATION_FILES,),
        Scope.INNER: (_DOMAIN_FILES, _APPLICATION_FILES),
        Scope.ADAPTERS: ("src/**/infrastructure/**/*.ts", "src/**/interfaces/**/*.ts"),
        Scope.FILL: tuple(f"src/**/*.{home.value}.ts" for home in RegionHome),
        Scope.SOURCE: ("src/**/*.ts",),
        Scope.TESTS: ("tests/**/*.ts",),
    }
)


def scope_paths(scope: Scope) -> tuple[str, ...]:
    """Return a rule file's `paths:` globs: its scope's files, a Fill file by its suffix."""
    return _SCOPES[scope]


def relative_path(importer: str, target: str) -> str:
    """Return `target`'s path relative to `importer`'s folder, starting `./` or `../`."""
    relative = posixpath.relpath(target, posixpath.dirname(importer))
    return relative if relative.startswith("../") else f"./{relative}"


def import_path(importer: str, target: str) -> str:
    """Return the module specifier `importer` uses for `target`: relative, with `.js`."""
    return relative_path(importer, target).removesuffix(".ts") + ".js"
