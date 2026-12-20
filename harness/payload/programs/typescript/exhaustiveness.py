"""Whether a switch is over a finite type and exhausts it, asked of the type checker by a probe.

The harness writes no compiler-API helper (ADR-0054), so it asks tsc the way
a programmer would: a scratch copy of the file, never the work tree, gets two
declarations per switch, each on a line of its own, that fail to type-check
exactly when the answer is yes or no.

- The discriminant is first bound to a `const`, which the switch then reads,
  so its cases narrow that one name whatever expression it was.
- The finite probe declares a value of a type that is `true` when the
  discriminant's type lists its cases, a literal, a union of literals, an
  enum, a boolean or a template of literals, and `false` for a type with
  values beyond any list, `string`, `number`, `bigint`, `symbol`, a template
  pattern, an object, a simple type (a primitive branded by an object), `any`
  or `unknown`; it assigns `false` to it, so it fails on a finite type. A
  single literal counts, so a switch over an aggregate's one event is held
  before its second arrives.
- The exhaustion probe, for a switch with no `default`, adds one holding the
  narrowed discriminant as `never`, which fails while a case is missing. It
  opens the body, so no case falls through into it and widens what it holds.

Both fail with tsc's "is not assignable" error, TS2322; any other error,
anywhere, is not read. A file that does not type-check can leave a
discriminant `any`, which reads as not finite, so the Scenario ring's type
check is what keeps that from passing.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from payload.programs.typescript.switches import Switch

PREFIX = "__harness"
# `true` for a type that lists its cases, distributed over a union's members; never, any and
# unknown list none. A simple type, a primitive branded by an object, is an object. A string
# or number lists its cases when a record keyed by it has no index signature, so `{}` is not
# one: `string`, `number`, a template pattern have one; a literal and an enum member do not.
FINITE = (
    "[T] extends [never] ? false : unknown extends T ? false : T extends unknown ? "
    "(T extends object ? false : "
    "T extends string | number ? ({} extends Record<T, 1> ? false : true) : "
    "bigint extends T ? false : symbol extends T ? false : true) "
    ": false"
)


@dataclass(frozen=True)
class SwitchType:
    """What the type checker says of a switch: over a finite type or not, and exhausted or not."""

    finite: bool
    exhausted: bool


@dataclass(frozen=True)
class Probed:
    """A file's probed text, and each switch's finite and exhaustion probe lines, by index.

    A switch with a `default` has no exhaustion probe.
    """

    text: bytes
    finite_lines: tuple[int, ...]
    exhaust_lines: tuple[int | None, ...]


def probe(source: bytes, switches: Sequence[Switch]) -> Probed:
    """Return `source` with every switch probed, and where each probe's line is."""
    splices = [
        splice for index, switch in enumerate(switches) for splice in _splices(index, switch)
    ]
    probed = source
    for splice in sorted(splices, key=lambda splice: (-splice.start, splice.order)):
        probed = probed[: splice.start] + splice.text + probed[splice.end :]
    lines = probed.split(b"\n")
    return Probed(
        probed,
        tuple(_line_of(lines, _name("finite", index)) for index in range(len(switches))),
        tuple(
            None if switch.default else _line_of(lines, _name("exhaust", index))
            for index, switch in enumerate(switches)
        ),
    )


def switch_types(probed: Probed, failing: Collection[int]) -> tuple[SwitchType, ...]:
    """Return each switch's type, from the probe lines the type checker failed in its file."""
    return tuple(
        SwitchType(finite=finite in failing, exhausted=exhaust is None or exhaust not in failing)
        for finite, exhaust in zip(probed.finite_lines, probed.exhaust_lines, strict=True)
    )


@dataclass(frozen=True)
class _Splice:
    """Bytes `start` to `end` replaced by `text`; `order` settles splices at one offset.

    A splice applied later lands before one applied earlier at the same
    offset, so an opening is applied first and a closing last: a switch that
    ends where another begins closes before the other opens.
    """

    start: int
    end: int
    text: bytes
    order: int


OPENING, PROBE, CLOSING = 0, 1, 2


def _splices(index: int, switch: Switch) -> list[_Splice]:
    """Return the splices that probe one switch."""
    bound, finite, is_finite = (_name(kind, index) for kind in ("switch", "finite", "is_finite"))
    opened = (
        f"{{ const {bound} = ({switch.discriminant});\n"
        f"type {is_finite}<T> = {FINITE};\n"
        f"const {finite}: {is_finite}<typeof {bound}> = false;\n"
    )
    splices = [
        _Splice(switch.start, switch.start, opened.encode(), OPENING),
        _Splice(*switch.value, f"({bound})".encode(), PROBE),
        _Splice(switch.end, switch.end, b"\n}", CLOSING),
    ]
    if not switch.default:
        exhaust = f"\ndefault: {{\nconst {_name('exhaust', index)}: never = {bound};\n}}\n"
        splices.append(_Splice(switch.opening, switch.opening, exhaust.encode(), PROBE))
    return splices


def _name(kind: str, index: int) -> str:
    return f"{PREFIX}_{kind}_{index}"


def _line_of(lines: list[bytes], name: str) -> int:
    """Return the line, from 1, that declares the probe `name`.

    Raises:
        ValueError: no line declares it, so a splice landed where it was not meant to.
    """
    declared = f"const {name}:".encode()
    found = next(
        (number for number, line in enumerate(lines, 1) if line.startswith(declared)), None
    )
    if found is None:
        msg = f"the probed text declares no {name} on a line of its own"
        raise ValueError(msg)
    return found
