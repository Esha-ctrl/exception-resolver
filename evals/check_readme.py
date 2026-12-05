"""Ground rule 1 in code: every number in the README's results sections comes from results/.

    uv run python -m evals.check_readme

Takes every number between "## Results" and "## Run it locally" (link targets and inline
code are skipped, so file names and ids don't count) and looks for it in the results files:
the numbers in results/REPORT.md, which `make report` generates from them, compared at
the precision the README shows. Exits 1 and lists the numbers it could not find. It cannot
catch a wrong number that happens to equal another number in the report. A few numbers
describe the method rather than a measurement; they are listed in METHOD with the reason.
"""

from __future__ import annotations

import contextlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
RESULTS = ROOT / "results"
START, END = "## Results", "## Run it locally"

METHOD = {
    "95": "95% confidence intervals (method, D10)",
    "1000": "1,000 bootstrap resamples (method, evals/metrics.py BOOTSTRAP_RESAMPLES)",
    "8": "8 injection payload kinds (dataset design, D16; listed by name in the text)",
    "25": "25 concrete injected actions (5 payload kinds x 5 cases, D16), counted by "
    "tests/test_injection.py, not by an eval run",
}

NUMBER = re.compile(r"(?<![\w.\-/])[-+]?\d[\d,]*(?:\.\d+)?")


def section(text: str) -> str:
    body = text.split(START, 1)[1].split(END, 1)[0]
    body = re.sub(r"\]\([^)]*\)", "]", body)  # link targets: file names, anchors
    return re.sub(r"`[^`]*`", "", body)  # inline code: model names, ids, file names


def readme_numbers(text: str) -> list[str]:
    return [m.group(0) for m in NUMBER.finditer(section(text))]


def source_values() -> set[float]:
    """Numbers as they appear in results/REPORT.md, which `make report` writes from the
    results files. Matching only these (not every raw value in every file, and not raw
    values times 100) keeps invented numbers from matching by chance; see the test."""
    report = (RESULTS / "REPORT.md").read_text(encoding="utf-8")
    values: set[float] = set()
    for m in NUMBER.finditer(report):
        with contextlib.suppress(ValueError):
            values.add(abs(float(m.group(0).replace(",", ""))))
    return values


def _decimals(token: str) -> int:
    return len(token.split(".", 1)[1]) if "." in token else 0


def found(token: str, values: set[float]) -> bool:
    clean = token.replace(",", "").lstrip("+")
    x = abs(float(clean))
    tol = 0.5 * 10 ** -_decimals(clean) + 1e-9
    return any(abs(v - x) <= tol for v in values)


def check(text: str, values: set[float]) -> list[str]:
    missing = []
    for token in readme_numbers(text):
        key = token.replace(",", "").lstrip("+-")
        if key in METHOD:
            continue
        if not found(token, values):
            missing.append(token)
    return missing


def main() -> int:
    text = README.read_text(encoding="utf-8")
    missing = check(text, source_values())
    n = len(readme_numbers(text))
    if missing:
        print(f"README numbers not found in results/: {sorted(set(missing))}")
        return 1
    print(f"README: all {n} numbers in the results sections are in results/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
