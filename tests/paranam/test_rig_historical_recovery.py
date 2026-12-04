"""Regression tests for historical rig recovery."""

import pytest

from paranam.rig_historical_recovery import (
    extract_fixed_proposals,
    normalize_historical_notes,
)


@pytest.mark.parametrize("text, expected", [
    ("Bass: 5.5", 5.5),
    ("Bass: 5,5", 5.5),
    ("Bass: 5.5\nTreble: 4.5", 5.5),
    (r"Bass: 5.5\nTreble: 4.5", 5.5),
    ("Bass 5.5, Treble 4.5", 5.5),
    ("Bass: 0.0", 0.0),
    ("Bass: -2.5", -2.5),
    ("Bass: 4-8", None),
    ("Bass: 4.0–8.0", None),
    (r"Bass: 4.0\u20138.0", None),
    ("Bass: 4.0 — 8.0", None),
    ("Bass: 4\nBass: 6", None),
])
def test_historical_parser(text, expected):

    proposals = extract_fixed_proposals(
        text, ["Bass"]
    )

    actual = (
        proposals[0]["value"]
        if proposals else None
    )

    assert actual == expected

    assert all(
        not item["confirmed"]
        for item in proposals
    )


def test_triaxis_historical_notes():

    notes = (
        r"Treble: 4.5\n"
        r"Middle: 4.0\n"
        r"Bass: 5.5\n"
        r"Lead 1: 0.0\n"
        r"Master: 4.0\n"
        r"Presence: 0.0\n"
        r"Dynamic Voice: 3.0"
    )

    expected = {
        "Treble": 4.5,
        "Middle": 4.0,
        "Bass": 5.5,
        "Lead 1 Drive": 0.0,
        "Master": 4.0,
        "Presence": 0.0,
        "Dynamic Voice": 3.0,
    }

    result = extract_fixed_proposals(
        notes, list(expected)
    )

    assert {
        item["parameter"]: item["value"]
        for item in result
    } == expected


def test_normalization_preserves_unicode():

    text = r"Étage de puissance\nMesa\u20132:90"

    assert normalize_historical_notes(text) == (
        "Étage de puissance\nMesa–2:90"
    )
