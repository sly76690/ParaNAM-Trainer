"""Rig context integration with the native capture session."""

import pytest

from nam.capture.project import load_project
from nam.capture.session import CaptureSession, CaptureSessionError

from paranam.rig_context import RigContext
from paranam.rig_context_registry import RigContextRegistry
from paranam.rig_context_binding import (
    PROJECT_KEY,
    activate_context,
    capture_reference,
)

from tests.capture.test_session import (
    _make_project_dir,
    _FakeRecorder,
)


@pytest.fixture
def environment(tmp_path, monkeypatch):

    import paranam.rig_context_binding as binding

    registry = RigContextRegistry(tmp_path / "registry")

    monkeypatch.setattr(
        binding, "RigContextRegistry", lambda: registry
    )

    directory = _make_project_dir(tmp_path / "project")
    project = load_project(directory)

    rig = RigContext(
        name="Physical test rig",
        fixed_settings={"Bass": 5.5},
        variable_settings=["Gain"],
    ).validate()

    registry.register(rig)

    reference = activate_context(
        project, rig.context_id, registry
    )

    return directory, project, registry, rig, reference


def test_capture_binding_persists(environment):

    directory, project, registry, rig, reference = environment

    recorder = _FakeRecorder(delay=256)
    session = CaptureSession(
        project, directory, recorder=recorder
    )

    entry = project.pending_entries()[0]
    session.capture_entry(entry)

    assert entry.status == "captured"
    assert capture_reference(entry)["context"] == reference

    restored = load_project(directory)

    saved = next(
        e for e in restored.entries
        if e.y_path == entry.y_path
    )

    assert capture_reference(saved)["context"] == reference


def test_invalid_context_blocks_audio(environment):

    directory, project, registry, rig, reference = environment

    project.user_metadata[PROJECT_KEY]["fingerprint"] = "invalid"

    recorder = _FakeRecorder(delay=256)
    session = CaptureSession(
        project, directory, recorder=recorder
    )

    entry = project.pending_entries()[0]

    with pytest.raises(
        CaptureSessionError, match="Invalid active rig context"
    ):
        session.capture_entry(entry)

    assert not recorder.calls
    assert entry.status == "pending"
    assert capture_reference(entry) is None
    assert not (directory / entry.y_path).exists()


def test_context_frozen_before_recording(environment):

    directory, project, registry, rig, first = environment

    revision = rig.revise(
        fixed_settings={"Bass": 6.0}
    )

    registry.register(revision)

    class ChangingRecorder(_FakeRecorder):

        def playrec(self, playback, sample_rate, **kwargs):

            activate_context(
                project,
                revision.context_id,
                registry,
            )

            return super().playrec(
                playback, sample_rate, **kwargs
            )

    session = CaptureSession(
        project,
        directory,
        recorder=ChangingRecorder(delay=256),
    )

    entry = project.pending_entries()[0]
    session.capture_entry(entry)

    assert capture_reference(entry)["context"] == first

    assert project.user_metadata[PROJECT_KEY][
        "context_id"
    ] == revision.context_id


def test_failed_recording_has_no_binding(environment):

    directory, project, registry, rig, reference = environment

    class FailingRecorder(_FakeRecorder):

        def playrec(self, *args, **kwargs):
            raise CaptureSessionError("Simulated interruption")

    session = CaptureSession(
        project,
        directory,
        recorder=FailingRecorder(delay=256),
    )

    entry = project.pending_entries()[0]

    with pytest.raises(CaptureSessionError):
        session.capture_entry(entry)

    assert entry.status == "pending"
    assert capture_reference(entry) is None
    assert not (directory / entry.y_path).exists()


def test_legacy_capture_without_context(environment):

    directory, project, registry, rig, reference = environment

    project.user_metadata.pop(PROJECT_KEY)

    session = CaptureSession(
        project,
        directory,
        recorder=_FakeRecorder(delay=256),
    )

    entry = project.pending_entries()[0]
    session.capture_entry(entry)

    assert entry.status == "captured"
    assert capture_reference(entry) is None
