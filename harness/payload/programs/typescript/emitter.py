"""The TypeScript Emitter (ADR-0048): renders the file plan and finishes every file.

Its output depends on the plan, its template files and the pinned formatter
alone: it spells paths, builds each file's view, renders the file's template
from it, and finishes each file with the target's header in that file's comment
syntax and then the formatter. It never runs a check.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from payload.programs.generator.plan import FileKind, RegionHome
from payload.programs.typescript import (
    application,
    contract_tests,
    domain,
    http,
    infrastructure,
    policy,
    read_model,
    scenario_tests,
)
from payload.programs.typescript.layout import file_path, fill_path, scope_paths
from payload.programs.typescript.rendering import Rendering
from payload.programs.typescript.templating import (
    SCAFFOLD_TEMPLATES,
    VALIDATE_PROBE_TEMPLATE,
    Templates,
    template_name,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.generator.core import Formatter, RenderInputs
    from payload.programs.generator.plan import PlannedFile, PlannedRegion
    from payload.programs.judgement_set.model import Scope
    from payload.programs.typescript.rendering import View

ViewBuilder = Callable[[str, Rendering], "View"]

VIEWS: Mapping[FileKind, ViewBuilder] = {
    FileKind.VALUE_TYPES: domain.value_types,
    FileKind.ACTORS: domain.actors,
    FileKind.DECISION: domain.static,
    FileKind.DEEP_READONLY: domain.static,
    FileKind.REGION_UNFILLED: domain.static,
    FileKind.CRASH: domain.crash,
    FileKind.AGGREGATE: domain.aggregate,
    FileKind.REPOSITORY_PORT: domain.repository_port,
    FileKind.ACTOR_INPUT: application.actor_input,
    FileKind.CONTROLLING_PORT: application.controlling_port,
    FileKind.COMMAND_HANDLER: application.command_handler,
    FileKind.REPOSITORY_FAKE: infrastructure.repository_fake,
    FileKind.EVENT_LOG_FAKE: infrastructure.event_log_fake,
    FileKind.REPOSITORY_CONTRACT: contract_tests.repository_contract,
    FileKind.FAKE_CONTRACT_TESTS: contract_tests.fake_contract_tests,
    FileKind.CONTROLLING_FAKE: infrastructure.controlling_fake,
    FileKind.RECORDING_PORT: application.recording_port,
    FileKind.RECORDING_FAKE: infrastructure.recording_fake,
    FileKind.DOMAIN_SERVICE: domain.domain_service,
    FileKind.POLICY: policy.policy,
    FileKind.READ_MODEL: read_model.read_model,
    FileKind.READ_MODEL_STORE: read_model.read_model_store,
    FileKind.READ_MODEL_FAKE: infrastructure.read_model_fake,
    FileKind.SCAFFOLD_CHECK: domain.static,
    FileKind.SCENARIO_TESTS: scenario_tests.scenario_tests,
    FileKind.SERVICE_TESTS: scenario_tests.service_scenario_tests,
    FileKind.POLICY_TESTS: scenario_tests.policy_scenario_tests,
    FileKind.READ_MODEL_TESTS: scenario_tests.read_model_scenario_tests,
    FileKind.HTTP_WIRE: http.http_wire,
    FileKind.COMMAND_CONTROLLER: http.command_controller,
    FileKind.READ_MODEL_CONTROLLER: http.read_model_controller,
}

COMMENT_PREFIX = {".ts": "//", ".yml": "#"}
# A rule file's frontmatter must open it, so no header goes above it.
UNHEADED = (".md",)


@dataclass(frozen=True)
class TypeScriptEmitter:
    """The Emitter for a TypeScript target: its header lines and its pinned formatter."""

    header: tuple[str, ...]
    formatter: Formatter
    templates: Templates = field(default_factory=Templates)

    def path(self, file: PlannedFile) -> str:
        """Return the generated file's path, relative to the context's home."""
        return file_path(file)

    def fill_path(self, region: PlannedRegion) -> str:
        """Return the region's Fill file path: `<element>.<home>.ts` where its layout puts it."""
        return fill_path(region)

    def scaffold(self, region: PlannedRegion) -> str:
        """Return the unfinished text of the region's scaffold."""
        return self.templates.render(SCAFFOLD_TEMPLATES[region.home], domain.scaffold(region))

    def probe(self, region: PlannedRegion) -> str:
        """Return the region's probe for the served-list run.

        A decide, service or projection region's probe is its scaffold; a
        validate region's admits every value, so the run goes on past the gate.
        """
        if region.home is RegionHome.VALIDATE:
            return self.templates.render(VALIDATE_PROBE_TEMPLATE, domain.scaffold(region))
        return self.scaffold(region)

    def render(self, file: PlannedFile, inputs: RenderInputs) -> str:
        """Return the unfinished text of one generated file."""
        view = VIEWS[file.kind](file.element, Rendering(self.path(file), inputs))
        return self.templates.render(template_name(file.kind), view)

    def finish(self, files: Mapping[str, str]) -> dict[str, bytes]:
        """Return each file with the header in its comment syntax, then formatted, as bytes."""
        headed = {path: self._headed(path, text) for path, text in files.items()}
        formatted = self.formatter.format(headed)
        return {path: formatted[path].encode("utf-8") for path in sorted(files)}

    def scope_paths(self, scope: Scope) -> tuple[str, ...]:
        """Return the globs of the files a rule file's scope covers, in the canonical layout."""
        return scope_paths(scope)

    def _headed(self, path: str, text: str) -> str:
        if not self.header or path.endswith(UNHEADED):
            return text
        prefix = COMMENT_PREFIX[path[path.rindex(".") :]]
        return "".join(f"{prefix} {line}\n" for line in self.header) + "\n" + text
