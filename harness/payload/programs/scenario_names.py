"""How a Scenario's generated test is named: its Slice, its Rule, then its own title (ADR-0035).

A test's full name joins its titles with a single right-pointing angle
quotation mark. The Emitter titles the tests this way and the ledger program
finds each Scenario's test by the same titles, so the naming is written once,
here.
"""

RULE_PREFIX = "Rule: "
SEPARATOR = " \N{SINGLE RIGHT-POINTING ANGLE QUOTATION MARK} "


def rule_title(rule: str) -> str:
    """Return the title of a Rule's group of tests: `Rule: A room is registered ...`."""
    return RULE_PREFIX + rule


def scenario_titles(slice_: str, rule: str, scenario: str) -> tuple[str, str, str]:
    """Return the titles a Scenario's test is nested under, outermost first, then its own."""
    return (slice_, rule_title(rule), scenario)


def full_name(titles: tuple[str, ...]) -> str:
    """Return a test's full name, its titles joined outermost first."""
    return SEPARATOR.join(titles)
