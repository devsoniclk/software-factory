"""EARS acceptance-criteria validation, the one rule the product enforces on text."""

import pytest

from backend.services.ears import check_criterion, validate_criteria


@pytest.mark.parametrize(
    "text",
    [
        "The system shall export a CSV.",
        "When the user clicks export, the system shall download a CSV.",
        "While the import runs, the system shall show progress.",
        "If the file is empty, the system shall warn the user.",
        "Where multi-tenancy is enabled, the system shall scope rows by tenant.",
    ],
)
def test_conforming_criteria(text):
    assert check_criterion(text)


@pytest.mark.parametrize(
    "text",
    ["export should be fast", "", "the system must do things"],
)
def test_non_conforming_criteria(text):
    assert not check_criterion(text)


def test_validate_criteria_reports_index_and_suggestion():
    warnings = validate_criteria(["When x, the system shall y.", "make it fast"])
    assert len(warnings) == 1
    warning = warnings[0]
    assert warning["index"] == 1
    assert warning["text"] == "make it fast"
    assert "the system shall" in warning["suggestion"]


def test_validate_criteria_is_silent_when_everything_conforms():
    assert validate_criteria(["The system shall log every export."]) == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("If the file is empty, warn the user.", "If the file is empty, the system shall warn the user"),
        ("when saved, show a toast", "When saved, the system shall show a toast"),
        ("While offline, the app should queue writes", "While offline, the system shall queue writes"),
        ("the system must do things", "When [condition], the system shall do things"),
        ("make it fast", "When [condition], the system shall make it fast"),
        ("When the import finishes", "When the import finishes, the system shall [action]"),
    ],
)
def test_suggestion_keeps_the_users_own_clause(text, expected):
    (warning,) = validate_criteria([text])
    assert warning["suggestion"] == expected


def test_a_suggestion_with_an_action_is_itself_valid_ears():
    texts = ["If the file is empty, warn the user.", "export should be fast", "Where enabled, log it"]
    for warning in validate_criteria(texts):
        assert check_criterion(warning["suggestion"]), warning
