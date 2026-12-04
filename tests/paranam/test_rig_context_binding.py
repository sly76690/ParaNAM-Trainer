"""Regression tests for project and capture rig context bindings."""

from types import SimpleNamespace
from copy import deepcopy

import pytest

from paranam.rig_context import RigContext
from paranam.rig_context_registry import RigContextRegistry

from paranam.rig_context_binding import (
    PROJECT_KEY,
    CAPTURE_KEY,
    activate_context,
    active_reference,
    bind_physical_capture,
    capture_reference,
    clear_active_context,
    resolve_reference,
)


@pytest.fixture
def environment(tmp_path):

    registry = RigContextRegistry(tmp_path / "storage")

    rig = RigContext(
        name="TriAxis Awake Lead",
        fixed_settings={"Bass": 5.5},
        variable_settings=["Gain", "Lead 2 Drive"],
    ).validate()

    registry.register(rig)

    project = SimpleNamespace(
        user_metadata={},
        control_specs=lambda: [
            SimpleNamespace(name="Gain"),
            SimpleNamespace(name="Lead 2 Drive"),
        ],
    )

    return registry, rig, project


def entry(status="captured"):
    return SimpleNamespace(
        status=status,
        user_metadata={},
    )


def test_legacy_project(environment):
    registry, rig, project = environment
    assert active_reference(project, registry) is None


def test_activate_context(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    assert reference["context_id"] == rig.context_id
    assert active_reference(project, registry) == reference


def test_resolve_reference(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    restored = resolve_reference(reference, registry)

    assert restored.to_dict() == rig.to_dict()


def test_mismatched_controls_rejected(environment):
    registry, rig, project = environment

    promoted = rig.promote("Bass")
    registry.register(promoted)

    with pytest.raises(ValueError, match="variables"):
        activate_context(
            project, promoted.context_id, registry
        )

    assert PROJECT_KEY not in project.user_metadata


def test_changed_project_controls_rejected(environment):
    registry, rig, project = environment

    activate_context(project, rig.context_id, registry)

    project.control_specs = lambda: [
        SimpleNamespace(name="Gain"),
    ]

    with pytest.raises(ValueError, match="controls"):
        active_reference(project, registry)


def test_reference_integrity(environment):
    registry, rig, project = environment

    activate_context(project, rig.context_id, registry)

    project.user_metadata[PROJECT_KEY]["fingerprint"] = "invalid"

    with pytest.raises(ValueError, match="integrity"):
        active_reference(project, registry)


def test_physical_capture_binding(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    captured = entry()
    bind_physical_capture(captured, reference)

    assert capture_reference(captured) == {
        "origin": "physical",
        "context": reference,
    }


def test_pending_capture_rejected(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    pending = entry("pending")

    with pytest.raises(ValueError):
        bind_physical_capture(pending, reference)

    assert CAPTURE_KEY not in pending.user_metadata


def test_context_change_preserves_previous_capture(environment):
    registry, rig, project = environment

    first = activate_context(
        project, rig.context_id, registry
    )

    original = entry()
    bind_physical_capture(original, first)

    before = deepcopy(original.user_metadata)

    revised = rig.revise(
        fixed_settings={"Bass": 6.0}
    )

    registry.register(revised)

    second = activate_context(
        project, revised.context_id, registry
    )

    new_capture = entry()
    bind_physical_capture(new_capture, second)

    assert original.user_metadata == before

    assert capture_reference(original)["context"] == first
    assert capture_reference(new_capture)["context"] == second


def test_recapture_replaces_virtual_provenance(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    captured = entry()

    captured.user_metadata = {
        "virtual_reamp": {"source": "previous"},
        "custom_note": "Preserve this",
    }

    bind_physical_capture(captured, reference)

    assert "virtual_reamp" not in captured.user_metadata
    assert captured.user_metadata["custom_note"] == "Preserve this"


def test_recapture_without_active_context(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    captured = entry()
    bind_physical_capture(captured, reference)

    clear_active_context(project)

    bind_physical_capture(
        captured,
        active_reference(project, registry),
    )

    assert capture_reference(captured) is None


def test_clear_active_preserves_capture(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    captured = entry()
    bind_physical_capture(captured, reference)

    clear_active_context(project)

    assert active_reference(project, registry) is None
    assert capture_reference(captured)["context"] == reference


def test_reference_is_independent(environment):
    registry, rig, project = environment

    reference = activate_context(
        project, rig.context_id, registry
    )

    captured = entry()
    bind_physical_capture(captured, reference)

    reference["context_id"] = "modified"

    assert capture_reference(captured)["context"][
        "context_id"
    ] == rig.context_id
