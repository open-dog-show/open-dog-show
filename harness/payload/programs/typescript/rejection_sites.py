"""Where a TypeScript file builds a rejection or a violation, found in its syntax tree (ADR-0054).

The ledger program finds an invariant Rule's home by its rejection's generated
name (ADR-0035). A Fill file builds a rejection as an object literal whose
`rejection` property is that name as a plain string literal: the discriminant
of the generated type the Fill's signature imports, which TypeScript holds the
literal to. The reference Fills import only their signature, never each
rejection type, so the search anchors on the discriminant, not on an import.
A site is named by the top-level declaration that holds the build: the
region's export, the one symbol the generated code calls, or a helper, a
function the same file declares at its top, followed to each call of it by
name the file makes and on to the export; a chain that never reaches the
export gives no site. A rejection reached any other way, through a constant,
an alias, a re-export or a helper in another file, is never found. The search
fails closed across those ways and never crosses a file. Within the export's
own declaration, and within a helper it names, it shows a build is there, not
that the build is returned: a build in an inner function never called counts.
Whether it is returned is the rejecting Scenario's to prove, which fails when
it is not (ADR-0035). Several builds in one symbol along one helper chain are
one site, as a site has no line; the same search also gives each site's
builds' lines, which the ledger's rendering on the pull request shows at the
commit and the committed entry never holds. A violation, what a validate Fill returns, is
found the same way by its message. In a generated file, which
the ledger trusts as generated, a build, a string or a property key is named by
the declarations that hold it, and nothing is followed.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.ledger.homes import Site
from payload.programs.typescript.scopes import scope_names
from payload.programs.typescript.syntax import parse, string_value, text, walk

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from tree_sitter import Node

DISCRIMINANT = "rejection"
NAMED = frozenset({"class_declaration", "function_declaration", "generator_function_declaration"})
DECLARATIONS = frozenset({"lexical_declaration", "variable_declaration"})


def rejection_sites(source: bytes, rejection: str, entry: str) -> tuple[Site, ...]:
    """Return each site at which the export `entry` builds the rejection named `rejection`."""
    return tuple(rejection_lines(source, rejection, entry))


def rejection_lines(source: bytes, rejection: str, entry: str) -> dict[Site, tuple[int, ...]]:
    """Return each site of the rejection `rejection` from `entry`, sorted, with its builds' lines.

    Lines are numbered from 1, each build's at the line it starts on.
    """
    return _reached(source, lambda node: _builds(node, rejection), entry)


def violation_sites(source: bytes, violation: str, entry: str) -> tuple[Site, ...]:
    """Return each site at which the export `entry` returns the violation message `violation`."""
    return tuple(violation_lines(source, violation, entry))


def violation_lines(source: bytes, violation: str, entry: str) -> dict[Site, tuple[int, ...]]:
    """Return each site of the violation `violation` from `entry`, sorted, with its lines."""
    return _reached(source, lambda node: string_value(node) == violation, entry)


def built_in(source: bytes, rejection: str) -> tuple[str, ...]:
    """Return the top-level declarations that build the rejection named `rejection`, sorted."""
    return _holders(source, lambda node: _builds(node, rejection))


def built_lines(source: bytes, rejection: str, symbol: str) -> tuple[int, ...]:
    """Return the lines on which the top-level `symbol` builds the rejection `rejection`, from 1."""
    builds = (node for node in walk(parse(source)) if _builds(node, rejection))
    return tuple(_line(node) for node in builds if _holder(node) == symbol)


def declaration_line(source: bytes, symbol: str) -> int | None:
    """Return the line the top-level declaration of `symbol` starts on, from 1; None if none."""
    for statement in parse(source).named_children:
        declaration = (
            statement.child_by_field_name("declaration")
            if statement.type == "export_statement"
            else statement
        )
        if declaration is None or declaration.type not in NAMED | DECLARATIONS:
            continue
        if symbol in _declared(declaration):
            return _line(statement)
    return None


def literal_in(source: bytes, literal: str) -> tuple[str, ...]:
    """Return the top-level declarations that hold the string literal `literal`, sorted."""
    return _holders(source, lambda node: string_value(node) == literal)


def keyed_in(source: bytes, key: str) -> tuple[str, ...]:
    """Return the top-level declarations that build an object with the property `key`, sorted."""
    return _holders(source, lambda node: node.type == "pair" and _key(node) == key)


def declares(source: bytes, symbol: str) -> bool:
    """Whether the file declares `symbol` at its top, exported or not."""
    return symbol in scope_names(parse(source))


def exports(source: bytes, name: str) -> bool:
    """Whether the file exports a declaration of its own as `name`; a re-export is none."""
    return _exported_as(parse(source), name) is not None


def _holders(source: bytes, matches: Callable[[Node], bool]) -> tuple[str, ...]:
    held = (_holder(node) for node in walk(parse(source)) if matches(node))
    return tuple(sorted({name for name in held if name is not None}))


def _builds(node: Node, rejection: str) -> bool:
    """Whether `node` is an object literal whose discriminant is the string `rejection`."""
    return node.type == "object" and any(
        _key(pair) == DISCRIMINANT and string_value(pair.child_by_field_name("value")) == rejection
        for pair in node.named_children
        if pair.type == "pair"
    )


def _key(pair: Node) -> str | None:
    key = pair.child_by_field_name("key")
    if key is not None and key.type == "property_identifier":
        return text(key)
    return string_value(key)


@dataclass(frozen=True)
class _Search:
    """One file's tree, the local name of the export searched from, and the name it exports."""

    root: Node
    local: str
    entry: str

    def calls_of(self, helper: str) -> Iterator[Node]:
        """Yield every call of the top-level `helper`, a local that shadows it left out."""
        for node in walk(self.root):
            function = node.child_by_field_name("function")
            if node.type == "call_expression" and _names(function, helper):
                yield node


def _names(function: Node | None, helper: str) -> bool:
    """Whether a call's function is the plain name `helper`, bound at the file's top."""
    if function is None or function.type != "identifier" or text(function) != helper:
        return False
    return _bound_at_top(function)


def _reached(
    source: bytes, matches: Callable[[Node], bool], entry: str
) -> dict[Site, tuple[int, ...]]:
    root = parse(source)
    local = _exported_as(root, entry)
    if local is None:
        return {}
    search = _Search(root, local, entry)
    builds: Iterable[Node] = (node for node in walk(root) if matches(node))
    found: dict[Site, set[int]] = {}
    for node in builds:
        for site in _follow(search, node, ()):
            found.setdefault(site, set()).add(_line(node))
    ordered = sorted(found, key=lambda site: (site.symbol, site.via))
    return {site: tuple(sorted(found[site])) for site in ordered}


def _line(node: Node) -> int:
    """Return the line `node` starts on, numbered from 1."""
    return node.start_point.row + 1


def _follow(search: _Search, node: Node, via: tuple[str, ...]) -> Iterator[Site]:
    """Yield the sites `node` reaches: in the export itself, or through calls of its helper."""
    holder = _holder(node)
    if holder is None or holder in via:
        return
    if holder == search.local:
        yield Site(search.entry, via)
        return
    for call in search.calls_of(holder):
        yield from _follow(search, call, (holder, *via))


def _holder(node: Node) -> str | None:
    """Return the name of the top-level declaration that holds `node`; None outside every one."""
    statement = node
    while statement.parent is not None and statement.parent.type != "program":
        statement = statement.parent
    if statement.type == "export_statement":
        declaration = statement.child_by_field_name("declaration")
        if declaration is None:
            return None
        statement = declaration
    if statement.type in NAMED:
        return text(statement.child_by_field_name("name"))
    if statement.type not in DECLARATIONS:
        return None
    declarator = next((d for d in statement.named_children if _within(node, d)), None)
    name = declarator.child_by_field_name("name") if declarator is not None else None
    return text(name) if name is not None and name.type == "identifier" else None


def _within(node: Node, ancestor: Node) -> bool:
    return ancestor.start_byte <= node.start_byte and node.end_byte <= ancestor.end_byte


def _exported_as(root: Node, entry: str) -> str | None:
    """Return the local name the file exports as `entry`; None when it exports none, or re-exports.

    A re-export, `export { decide } from "./other.js"`, names a declaration of
    another file, which the search never follows; so does an export of a name
    the file only imports.
    """
    for statement in root.named_children:
        if statement.type != "export_statement" or statement.child_by_field_name("source"):
            continue
        declaration = statement.child_by_field_name("declaration")
        if declaration is not None and entry in _declared(declaration):
            return entry
        for specifier in (n for n in walk(statement) if n.type == "export_specifier"):
            local = text(specifier.child_by_field_name("name"))
            exported = text(specifier.child_by_field_name("alias")) or local
            if exported == entry and local in _top_level(root):
                return local
    return None


def _top_level(root: Node) -> frozenset[str]:
    """Return the names the file's own top-level declarations bind; an import binds none here."""
    statements = (
        s.child_by_field_name("declaration") if s.type == "export_statement" else s
        for s in root.named_children
    )
    return frozenset(
        name
        for s in statements
        if s is not None and s.type in NAMED | DECLARATIONS
        for name in _declared(s)
    )


def _declared(declaration: Node) -> frozenset[str]:
    """Return the names a declaration binds by a plain name: a function's, or each declarator's."""
    if declaration.type in NAMED:
        return frozenset({text(declaration.child_by_field_name("name"))})
    names = (d.child_by_field_name("name") for d in declaration.named_children)
    return frozenset(text(name) for name in names if name is not None and name.type == "identifier")


def _bound_at_top(reference: Node) -> bool:
    """Whether the nearest scope that declares the name `reference` reads is the file's top."""
    name = text(reference)
    scope = reference.parent
    while scope is not None:
        if name in scope_names(scope):
            return scope.type == "program"
        scope = scope.parent
    return False
