import json
from pathlib import Path
import numpy as np
import pytest
import soundfile as sf
from tests.paranam.test_sly_capture_manager import native, recorded
from tests.paranam.test_virtual_reamp import IDENTITY
from paranam.virtual_dataset import DerivedJob
from paranam.virtual_reamp import Stage, Cancelled
from paranam.sly_library import CaptureLibrary, sha256
from nam.capture.project import CaptureProject
from nam.capture.export import build_data_config


def test_derived_metadata_splits_input_hashes_and_originals(native, tmp_path):
    recorded(native, 6)
    recorded(native, 7, split="validation")
    originals = {
        p.relative_to(native.directory).as_posix(): sha256(p)
        for p in native.directory.rglob("*")
        if p.is_file()
    }
    job = DerivedJob(
        native.directory,
        tmp_path / "derived",
        [Stage(str(IDENTITY), input_db=3, output_db=-1)],
    )
    assert job.generate()["completed"] == 2
    assert not (job.root / "capture_project.json").exists()
    job.create_project(tmp_path / "library")
    derived = CaptureProject.model_validate_json(
        (job.root / "capture_project.json").read_text()
    )
    assert [e.params for e in derived.entries] == [
        e.params for e in native.project.entries
    ]
    assert [e.split for e in derived.entries] == ["train", "validation"]
    assert [e.delay for e in derived.entries] == [-1, -1]
    assert derived.alignment_lead_samples == native.project.alignment_lead_samples
    assert derived.output_level_dbu is None
    assert sha256(job.root / "virtual_sources/capture_project.json") == sha256(
        native.directory / "capture_project.json"
    )
    for old, new in zip(native.project.entries, derived.entries):
        x, rate = sf.read(native.directory / old.y_path)
        y, new_rate = sf.read(job.root / new.y_path)
        assert rate == new_rate == 48000 and len(y) == len(x)
        np.testing.assert_allclose(y, x * 10 ** (0.1), rtol=2e-6, atol=1e-7)
        assert sha256(job.root / new.capture_input) == sha256(
            native.directory / native.project.input_for_split(old.split)
        )
        assert new.user_metadata["virtual_reamp"]["render"]["source_sha256"] == sha256(
            native.directory / old.y_path
        )
        assert (
            new.qa.end_timing_detected is None
        )  # Never reuse the old signal's QA as newly measured evidence.
    assert (
        len(build_data_config(derived)["train"]) == 1
        and len(build_data_config(derived)["validation"]) == 1
    )
    assert len(CaptureLibrary(tmp_path / "library").read()["captures"]) == 2
    assert originals == {
        p.relative_to(native.directory).as_posix(): sha256(p)
        for p in native.directory.rglob("*")
        if p.is_file()
    }
    assert job.create_project() == job.root
    assert job.generate()["status"] == "complete"


def test_cancel_resume_and_no_reprocessing_completed_file(native, tmp_path):
    recorded(native, 6)
    recorded(native, 7, split="validation")
    job = DerivedJob(native.directory, tmp_path / "resume", [Stage(str(IDENTITY))])
    with pytest.raises(Cancelled):
        job.generate(cancel=lambda: len(job.state["completed"]) == 1)
    assert job.summary()["status"] == "cancelled"
    first = job.root / job.state["completed"]["0"]["output"]
    old = (first.stat().st_mtime_ns, sha256(first))
    with pytest.raises(ValueError, match="Finish"):
        job.create_project()
    resumed = DerivedJob(native.directory, job.root, [Stage(str(IDENTITY))])
    assert resumed.generate()["completed"] == 2
    assert (first.stat().st_mtime_ns, sha256(first)) == old
    resumed.create_project()


def test_resume_refuses_changed_models_settings_sources_or_outputs(native, tmp_path):
    recorded(native)
    model = tmp_path / "model.nam"
    model.write_bytes(IDENTITY.read_bytes())
    job = DerivedJob(native.directory, tmp_path / "resume", [Stage(str(model))])
    job.generate()
    with pytest.raises(ValueError, match="changed"):
        DerivedJob(native.directory, job.root, [Stage(str(model), output_db=1)])
    output = job.root / job.state["completed"]["0"]["output"]
    output.write_bytes(b"broken")
    with pytest.raises(ValueError, match="SHA-256"):
        job.create_project()
    model.write_text(model.read_text() + " ")
    with pytest.raises(ValueError, match="changed"):
        DerivedJob(native.directory, job.root, [Stage(str(model))])


def test_no_overwrite_existing_project_and_clipped_derivatives_excluded(
    native, tmp_path
):
    recorded(native)
    with pytest.raises(ValueError, match="separate"):
        DerivedJob(
            native.directory, native.directory / "nested", [Stage(str(IDENTITY))]
        )
    destination = tmp_path / "existing"
    destination.mkdir()
    (destination / "user.txt").write_text("keep")
    with pytest.raises(ValueError, match="Destination"):
        DerivedJob(native.directory, destination, [Stage(str(IDENTITY))])
    job = DerivedJob(
        native.directory, tmp_path / "clipped", [Stage(str(IDENTITY), output_db=40)]
    )
    assert job.generate()["clipped"] == 1
    job.create_project()
    derived = CaptureProject.model_validate_json(
        (job.root / "capture_project.json").read_text()
    )
    assert derived.entries[0].qa.clipping
    assert not derived.captured_entries()
    assert (destination / "user.txt").read_text() == "keep"


def test_derived_native_project_is_ready_for_manual_hypera2_training(
    workspace, tmp_path
):
    from paranam.workspace import Workspace
    from nam.capture.export import build_hyper_a2_model_config

    for entry in workspace.project.entries:
        samples, rate = sf.read(
            workspace.directory / workspace.project.input_for_split(entry.split),
            dtype="float32",
        )
        (workspace.directory / entry.y_path).parent.mkdir(parents=True, exist_ok=True)
        sf.write(
            workspace.directory / entry.y_path, samples * 0.5, rate, subtype="FLOAT"
        )
        entry.status = "captured"
        entry.delay = 0
    workspace.save()
    job = DerivedJob(
        workspace.directory, tmp_path / "ready-project", [Stage(str(IDENTITY))]
    )
    job.generate()
    job.create_project()
    derived = Workspace(job.root)
    assert derived.validation_matches()
    assert derived.training_ready()
    assert not derived.plan_changed()
    config = build_hyper_a2_model_config(derived.project)
    assert "HyperA2" in str(config)


def test_source_metadata_contradictions_are_blocked(native, tmp_path):
    recorded(native)
    data = build_data_config(native.project)
    data["train"][0]["params"]["Gain"] = 7
    (native.directory / "data.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="parameters"):
        DerivedJob(native.directory, tmp_path / "bad", [Stage(str(IDENTITY))])


def test_checkpoint_before_wav_publication_recovers_after_interruption(
    native, tmp_path
):
    import os

    recorded(native)
    stages = [Stage(str(IDENTITY))]
    job = DerivedJob(native.directory, tmp_path / "interrupted", stages)
    job.generate()
    record = job.state["completed"]["0"]
    output = job.root / record["output"]
    fingerprint = sha256(output)
    os.rename(output, job.root / record["temporary"])
    job.state["status"] = "running"
    job.save()
    resumed = DerivedJob(native.directory, job.root, stages)
    assert resumed.generate()["completed"] == 1
    assert sha256(output) == fingerprint
    assert not (job.root / record["temporary"]).exists()


def test_legacy_unknown_calibration_and_windows_are_not_invented(native, tmp_path):
    recorded(native)
    path = native.directory / "capture_project.json"
    raw = json.loads(path.read_text())
    for name in (
        "input_level_dbu",
        "output_level_dbu",
        "capture_level_dbfs",
        "train_window",
        "validation_window",
    ):
        raw.pop(name, None)
    path.write_text(json.dumps(raw))
    original = path.read_bytes()
    job = DerivedJob(native.directory, tmp_path / "unknowns", [Stage(str(IDENTITY))])
    job.generate()
    job.create_project()
    project = CaptureProject.model_validate_json(
        (job.root / "capture_project.json").read_text()
    )
    assert project.input_level_dbu is None and project.output_level_dbu is None
    assert project.capture_level_dbfs is None
    assert not project.captured_entries()
    assert any(
        "window is unknown" in issue
        for issue in project.entries[0].user_metadata["sly_manager"]["import_issues"]
    )
    assert path.read_bytes() == original
    assert (job.root / "virtual_sources/capture_project.json").read_bytes() == original
