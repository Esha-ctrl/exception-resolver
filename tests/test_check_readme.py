"""The README check passes on the README and catches numbers that are not in results/."""

from __future__ import annotations

from evals.check_readme import README, check, source_values


def test_every_readme_number_is_in_the_results():
    assert check(README.read_text(encoding="utf-8"), source_values()) == []


def test_invented_numbers_are_caught():
    text = README.read_text(encoding="utf-8")
    fake = "Accuracy 98.7%, cost EUR 0.0199 per case, p95 14.2 s, total EUR 2.44.\n"
    missing = check(text.replace("## Results\n", "## Results\n" + fake, 1), source_values())
    assert set(missing) == {"98.7", "0.0199", "14.2", "2.44"}


def test_link_targets_and_code_are_not_numbers():
    text = (
        "## Results\n[file](results/20261205-1.json) `claude-sonnet-5-5` D2026-0052\n"
        "## Run it locally"
    )
    assert check(text, set()) == []
