"""The cycles of a dependency graph: its strongly connected components (CA-DEP-03).

A node is on a cycle when it reaches itself: it shares a strongly connected
component with another node, or it depends on itself. Kosaraju's two passes
find the components; both walk iteratively, so a long chain of imports never
runs into Python's recursion limit, and in sorted order, so the result is the
same on every run.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping

type Graph = Mapping[str, Collection[str]]
"""Each node and the nodes it depends on."""


def cycles(graph: Graph) -> dict[str, frozenset[str]]:
    """Return each node on a cycle, mapped to every node of the cycle's component."""
    on_cycle: dict[str, frozenset[str]] = {}
    for component in components(graph):
        node = min(component)
        if len(component) > 1 or node in graph.get(node, ()):
            on_cycle.update(dict.fromkeys(component, component))
    return on_cycle


def components(graph: Graph) -> list[frozenset[str]]:
    """Return the graph's strongly connected components, every node in exactly one."""
    reverse: dict[str, set[str]] = {}
    for node, targets in graph.items():
        for target in targets:
            reverse.setdefault(target, set()).add(node)
    assigned: set[str] = set()
    found = []
    for node in reversed(_finish_order(graph)):
        if node not in assigned:
            component = frozenset(_reached(reverse, node, assigned))
            assigned |= component
            found.append(component)
    return found


def _finish_order(graph: Graph) -> list[str]:
    """Return every node in the order a depth-first walk finishes it."""
    seen: set[str] = set()
    order: list[str] = []
    for root in sorted({*graph, *(target for targets in graph.values() for target in targets)}):
        if root not in seen:
            seen.add(root)
            order.extend(_finished_from(graph, root, seen))
    return order


def _finished_from(graph: Graph, root: str, seen: set[str]) -> Iterator[str]:
    """Yield the nodes a depth-first walk from `root` finishes, marking each it enters `seen`."""
    stack = [(root, iter(sorted(graph.get(root, ()))))]
    while stack:
        node, targets = stack[-1]
        target = next((target for target in targets if target not in seen), None)
        if target is None:
            stack.pop()
            yield node
        else:
            seen.add(target)
            stack.append((target, iter(sorted(graph.get(target, ())))))


def _reached(graph: Mapping[str, set[str]], root: str, excluded: set[str]) -> set[str]:
    """Return every node `root` reaches in `graph` without entering one of `excluded`."""
    reached = {root}
    stack = [root]
    while stack:
        for target in graph.get(stack.pop(), set()) - excluded - reached:
            reached.add(target)
            stack.append(target)
    return reached
