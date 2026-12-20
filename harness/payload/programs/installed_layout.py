"""Where a runtime reads the Payload's instruction files in a target (ADR-0036, ADR-0049).

The installed layout's names, each spelt once: the root file of the Always-on
layer and the one-line file Claude Code reads it through, the rule files'
folder and the skills' folder, the settings file Claude Code runs its hooks
from, and the extension every instruction file carries. A folder's name is
given with its trailing slash, as a path under it starts; `RULES_FOLDER` is
the rule files' folder as a path is joined to it.
"""

AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"
RULES_FOLDER = ".claude/rules"
RULES = f"{RULES_FOLDER}/"
SKILLS = ".claude/skills/"
MARKDOWN = ".md"
SETTINGS = ".claude/settings.json"
