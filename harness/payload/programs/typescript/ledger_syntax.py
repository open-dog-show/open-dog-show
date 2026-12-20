"""What the ledger program reads in the TypeScript Stack's files, from their syntax trees.

The names it searches by are the TypeScript Emitter's: a decide Fill exports
`decide` and a validate Fill `validate`, as their scaffolds declare them; a
value type `T` is built by the generated `toT`; a handler names the Decision
model it saves on under the `decisionModel` key; and an actor check compares
the Actor's name to each allowed one as a string literal. A rename in the
Emitter leaves the ledger with nothing to find, so its entries go unresolved
and the ledger Gate fails, never silently stale.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.generator.plan import RegionHome
from payload.programs.ledger.entry import HomeKind
from payload.programs.ledger.homes import Site
from payload.programs.typescript.rejection_sites import (
    built_in,
    built_lines,
    declaration_line,
    declares,
    keyed_in,
    literal_in,
    rejection_lines,
    rejection_sites,
    violation_lines,
    violation_sites,
)

if TYPE_CHECKING:
    from payload.programs.ledger.entry import Home

EXPORTS = {RegionHome.DECIDE: "decide", RegionHome.VALIDATE: "validate"}
"""The symbol each Fill kind exports, as its scaffold template declares it."""
CONDITIONAL_SAVE = "decisionModel"


@dataclass(frozen=True)
class TypeScriptLedgerSyntax:
    """The ledger's reading of TypeScript files, every answer from the file's syntax tree."""

    def decide_sites(self, source: bytes, rejection: str) -> tuple[Site, ...]:
        """Return each site at which a decide Fill's export builds the rejection `rejection`."""
        return rejection_sites(source, rejection, EXPORTS[RegionHome.DECIDE])

    def validate_sites(self, source: bytes, violation: str) -> tuple[Site, ...]:
        """Return each site at which a validate Fill's export returns the violation `violation`."""
        return violation_sites(source, violation, EXPORTS[RegionHome.VALIDATE])

    def builders(self, source: bytes, rejection: str) -> tuple[str, ...]:
        """Return the declarations of a generated file that build the rejection `rejection`."""
        return built_in(source, rejection)

    def actor_checks(self, source: bytes, actor: str) -> tuple[str, ...]:
        """Return the declarations of a generated file that compare the Actor to `actor`."""
        return literal_in(source, actor)

    def conditional_saves(self, source: bytes) -> tuple[str, ...]:
        """Return the declarations of a generated handler that save on its Decision model."""
        return keyed_in(source, CONDITIONAL_SAVE)

    def constructor(self, source: bytes, value_type: str) -> str | None:
        """Return the generated `to<value_type>` when the value-types file declares it."""
        name = f"to{value_type}"
        return name if declares(source, name) else None

    def lines(self, source: bytes, home: Home) -> tuple[int, ...]:
        """Return the lines of `source` that hold the home: each build, or the declaration."""
        built = home.builds or ""
        site = Site(home.at.symbol, home.via)
        match home.kind:
            case HomeKind.DECIDE:
                return rejection_lines(source, built, EXPORTS[RegionHome.DECIDE]).get(site, ())
            case HomeKind.VALIDATE:
                return violation_lines(source, built, EXPORTS[RegionHome.VALIDATE]).get(site, ())
            case HomeKind.ACTOR_CHECK | HomeKind.EXISTENCE_CHECK:
                return built_lines(source, built, home.at.symbol)
            case HomeKind.VALUE_TYPE:
                line = declaration_line(source, home.at.symbol)
                return () if line is None else (line,)
