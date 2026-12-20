"""The grill-with-docs skill's Feature cut script (ADR-0052, ADR-0054): a thin entry point.

Run from the Payload's uv project, as the skill gives the command: `uv run
--locked --no-dev --directory <the project> python <this skill>/scripts/feature_cut.py
propose-thread|cut <target-root> ...`, the Feature cut's one-session route. A
skill's folder name is hyphenated, so the script is no importable module,
and Python puts its own folder on the path, not the project's: it adds the
working directory, which `uv run --directory` makes the project, and runs
the Feature cut program.
"""

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    runpy.run_module("payload.programs.feature_cut.program", run_name="__main__", alter_sys=True)
