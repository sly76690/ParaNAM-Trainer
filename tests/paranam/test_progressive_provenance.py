"""Regression tests for individual capture provenance."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from paranam.rig_context_binding import CAPTURE_KEY

from paranam.progressive_provenance import (
    classify_capture,
)


def entry(metadata=None, status="captured", mute=False):

    return SimpleNamespace(
        status=status,
        synthetic_mute=mute,
        qa=None,
        user_metadata=metadata or {},
    )


def physical_binding():

    return {
        "origin": "physical",
        "context": {
            "version": 1,
            "context_id": "test-context",
            "fingerprint": "test-fingerprint",
            "metadata_sha256": "test-hash",
        },
    }


def test_historical_capture_requires_review():

    result = classify_capture(entry())

    assert result.origin == "historical"
    assert result.status == "review_required"


def test_physical_capture_is_candidate():

    result = classify_capture(entry({
        CAPTURE_KEY: physical_binding(),
    }))

    assert result.origin == "physical"
    assert result.status == "candidate"


def test_virtual_capture_requires_review():

    result = classify_capture(entry({
        "virtual_reamp": {
            "stages": ["Power amplifier"],
        },
    }))

    assert result.origin == "virtual"
    assert result.status == "review_required"


def test_virtual_origin_overrides_physical_binding():

    result = classify_capture(entry({
        CAPTURE_KEY: physical_binding(),
        "virtual_reamp": {
            "stages": ["Mesa 2:90"],
        },
    }))

    assert result.origin == "virtual"
    assert result.status == "review_required"
    assert result.binding == physical_binding()


@pytest.mark.parametrize("state", [
    "excluded",
    "skipped",
    "error",
    "pending",
])
def test_unavailable_capture_rejected(state):

    result = classify_capture(entry({
        "sly_manager": {"state": state},
    }))

    assert result.status == "incompatible"


def test_pending_native_capture_rejected():

    result = classify_capture(
        entry(status="pending")
    )

    assert result.status == "incompatible"


def test_synthetic_mute_requires_review():

    result = classify_capture(entry(mute=True))

    assert result.origin == "synthetic"
    assert result.status == "review_required"


def test_incomplete_binding_requires_review():

    result = classify_capture(entry({
        CAPTURE_KEY: {"origin": "physical"},
    }))

    assert result.status == "review_required"


def test_unknown_origin_requires_review():

    binding = physical_binding()
    binding["origin"] = "unknown"

    result = classify_capture(entry({
        CAPTURE_KEY: binding,
    }))

    assert result.status == "review_required"


def test_metadata_preserved():

    capture = entry({
        CAPTURE_KEY: physical_binding(),
        "virtual_reamp": {
            "stages": ["Mesa 2:90"],
        },
    })

    original = deepcopy(capture.user_metadata)

    result = classify_capture(capture)

    result.binding["origin"] = "changed"
    result.virtual_reamp["stages"].append("Changed")

    assert capture.user_metadata == original
