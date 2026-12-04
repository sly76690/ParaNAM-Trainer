"""Native Workspace migration tests: only temporary files and synthetic WAVs."""

import copy
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from nam.capture.params import KnobSpec, SwitchSpec
from nam.capture.planner import (
    _grid_capacity,
    _capture_grid_values,
    sample_unique_settings,
)
from nam.capture.project import (
    CaptureProject,
    CaptureEntryModel,
    KnobModel,
    QAModel,
    WindowModel,
)
from nam.capture.export import build_data_config
from nam.models.parametric._active_learning_params import quantize_to_capture_grid
from nam.models.parametric._spec import ParamSpec
from paranam.workspace import Workspace, DEFAULTS
from paranam.capture_manager import CaptureManager, capture_state
from paranam import capture_merge

VALUES = (6.0, 6.5, 7.0, 7.5, 8.0, 9.0, 10.0)


@pytest.fixture
def native(tmp_path):
    root = tmp_path / "native"
    root.mkdir()
    controls = [
        KnobSpec("Gain", 6, 10, allowed_values=VALUES),
        SwitchSpec("Channel", ("Clean", "Lead"), option_indices=(1, 0)),
    ]
    project = CaptureProject(
        name="Native",
        knobs=[KnobModel.from_knob_spec(c) for c in controls],
        sample_rate=48000,
        input_level_dbu=18,
        output_level_dbu=18,
        capture_level_dbfs=-6,
        alignment_lead_samples=4,
        user_metadata={"fixed_settings": {"preset": "TriAxis"}},
    )
    project.train_window = project.validation_window = WindowModel(
        start_seconds=0, stop_seconds=None, ny=128
    )
    for split in ("train", "validation"):
        signal = np.sin(np.arange(1024) * 0.1).astype(np.float32) * 0.1
        sf.write(
            root / project.input_for_split(split),
            signal * (1 if split == "train" else 0.5),
            48000,
            subtype="FLOAT",
        )
    ws = Workspace.__new__(Workspace)
    ws.directory, ws.project = root, project
    ws.preferences = copy.deepcopy(DEFAULTS)
    ws.preferences.update(
        capture_type="parametric",
        input_mode="custom",
        custom_input=project.train_input,
        n_train=1,
        n_validation=1,
        capture_level_dbfs=-6,
    )
    ws.draft_controls = [c.to_dict() for c in controls]
    ws.save()
    return ws


def recorded(ws, value=6.0, split="train", channel="Clean"):
    manager = CaptureManager(ws)
    entry = manager.add([(split, {"Gain": value, "Channel": channel})])[0]
    (ws.directory / entry.y_path).parent.mkdir(parents=True, exist_ok=True)
    sf.write(
        ws.directory / entry.y_path,
        np.sin(np.arange(1024) * 0.1) * 0.05,
        48000,
        subtype="FLOAT",
    )
    entry.status = "captured"
    entry.delay = -1
    entry.qa = QAModel(peak=-26, end_timing_detected=True, clock_drift_samples=0.01)
    ws.save()
    return entry


def test_irregular_grid_nearest_ties_capacity_and_switches():
    knob = KnobSpec("Gain", 6, 10, allowed_values=VALUES)
    spec = knob.to_param_spec()
    assert quantize_to_capture_grid([8.5], [spec]).item() == 8
    assert quantize_to_capture_grid([9.5], [spec]).item() == 9
    assert _grid_capacity([spec], 0.5) == 7
    assert {
        row["Gain"]
        for row in sample_unique_settings([spec], 7, seed=2, default_step=0.5)
    } == set(VALUES)
    assert KnobSpec.from_dict(knob.to_dict()) == knob
    assert ParamSpec.from_dict(spec.to_capture_dict()).allowed_values == VALUES
    assert "allowed_values" not in spec.to_dict()  # PNAM/Sonulab contract unchanged.


@pytest.mark.parametrize("values", [[], [float("nan")], [5], [11], "6,8"])
def test_invalid_custom_grids_are_rejected(values):
    with pytest.raises(ValueError):
        KnobSpec("Gain", 6, 10, allowed_values=values)


def test_native_avoid_min_semantics_are_not_engine_avoid_zero():
    knob = KnobSpec("Bias", -2, 2, avoid_zero=True, allowed_values=[-2, 0, 2])
    assert _capture_grid_values(knob.to_param_spec(), 0.5) == [0, 2]
    assert quantize_to_capture_grid([-2], [knob.to_param_spec()]).item() == 0


def test_avoid_limits_and_native_mute_endpoints():
    knob = KnobSpec(
        "Gain", 6, 10, allowed_values=VALUES, avoid_above=8, mute_at_min=True
    )
    assert _capture_grid_values(knob.to_param_spec(), 0.5) == [6, 6.5, 7, 7.5, 8]
    assert knob.mute_at_min


def test_native_add_edit_switches_and_duplicate_split_protection(native):
    manager = CaptureManager(native)
    entry = manager.add([("train", {"Gain": 6.5, "Channel": "Lead"})])[0]
    manager.edit(entry.y_path, {"Gain": 7.5, "Channel": "Clean"})
    assert native.project.entries[0].params == {"Gain": 7.5, "Channel": "Clean"}
    with pytest.raises(ValueError, match="Duplicate"):
        manager.add([("validation", {"Gain": 7.5, "Channel": "Clean"})])
    with pytest.raises(ValueError):
        manager.add([("train", {"Gain": 8.5, "Channel": "Lead"})])


def test_existing_wavs_are_immutable_and_recapture_uses_new_path(native):
    old = recorded(native)
    original = (native.directory / old.y_path).read_bytes()
    manager = CaptureManager(native)
    with pytest.raises(ValueError, match="immutable"):
        manager.edit(old.y_path, {"Gain": 7, "Channel": "Lead"})
    with pytest.raises(ValueError, match="confirmation"):
        manager.recapture([old.y_path])
    replacement = manager.recapture([old.y_path], confirmed=True)[0]
    assert replacement.y_path != old.y_path and replacement.status == "pending"
    assert (native.directory / old.y_path).read_bytes() == original
    assert native.project.unused_recordings[old.y_path]["entry"]["delay"] == -1


@pytest.mark.parametrize("state", ["excluded", "skipped", "error"])
def test_states_filter_native_dataset_without_changing_audio(native, state):
    entry = recorded(native)
    path = native.directory / entry.y_path
    original = path.read_bytes()
    manager = CaptureManager(native)
    manager.set_state([entry.y_path], state)
    assert capture_state(native.project.entries[0]) == state
    assert not build_data_config(native.project)["train"]
    assert not native.training_capture_entries()
    assert path.read_bytes() == original
    manager.set_state([entry.y_path], "included")
    assert len(build_data_config(native.project)["train"]) == 1


def test_native_synthetic_mute_does_not_bypass_explicit_exclusion(native):
    entry = recorded(native)
    entry.synthetic_mute = True
    native.save()
    assert len(build_data_config(native.project)["train"]) == 1
    CaptureManager(native).set_state([entry.y_path], "excluded")
    assert not build_data_config(native.project)["train"]
    assert not native.training_capture_entries()


def test_delete_retains_audio_and_history(native):
    entry = recorded(native)
    CaptureManager(native).delete([entry.y_path], confirmed=True)
    assert not native.project.entries
    assert (native.directory / entry.y_path).exists()
    assert list((native.directory / "history").rglob("capture_project.json"))


def test_grid_enrichment_and_missing_preserve_validation(native):
    entry = recorded(native, 9, "validation")
    manager = CaptureManager(native)
    manager.extend_grid("Gain", [8.5])
    assert native.project.entries[0].y_path == entry.y_path
    assert native.project.entries[0].split == "validation"
    assert 8.5 in native.project.control_specs()[0].allowed_values
    rows = manager.missing()
    assert all(row["params"] != entry.params for row in rows)
    pending = {"Gain": 8.5, "Channel": "Lead"}
    manager.generate_missing([pending], confirmed=True)
    assert native.project.entries[-1].params == pending
    manager.generate_missing([pending], confirmed=True)
    assert len(native.project.entries) == 2


def test_failed_write_restores_native_project_and_preferences(native, monkeypatch):
    import nam.capture.export as export

    prior = (native.directory / "capture_project.json").read_bytes()
    prefs = (native.directory / "paranam.json").read_bytes()
    original = export._atomic_write_json

    def fail(path, data):
        if Path(path).name == "data.json":
            raise OSError("disk full")
        original(path, data)

    monkeypatch.setattr(export, "_atomic_write_json", fail)
    with pytest.raises(OSError):
        CaptureManager(native).add([("train", {"Gain": 6, "Channel": "Clean"})])
    assert (native.directory / "capture_project.json").read_bytes() == prior
    assert (native.directory / "paranam.json").read_bytes() == prefs
    assert not native.project.entries


def test_frozen_queue_instance_cannot_be_edited(native):
    (native.directory.parent / "spec.json").write_text("{}")
    with pytest.raises(ValueError, match="Frozen"):
        CaptureManager(native)


def test_native_import_copy_preserves_switch_order_metadata_and_inputs(
    native, tmp_path
):
    entry = recorded(native)
    before = capture_merge.inventory(native.directory)
    review = capture_merge.preview([native.directory])
    assert review.summary()["compatible"] == 1
    imported = capture_merge.apply(review, tmp_path / "copy", confirmed=True)
    assert capture_merge.inventory(native.directory) == before
    assert imported.project.control_specs()[1].option_indices == (1, 0)
    assert imported.project.entries[0].delay == -1
    data = build_data_config(imported.project)["train"][0]
    assert (imported.directory / data["x_path"]).is_file()
    assert (imported.directory / data["y_path"]).read_bytes() == (
        native.directory / entry.y_path
    ).read_bytes()
    assert imported.project.capture_level_dbfs == -6


def test_085_unknown_metadata_imports_without_fabrication(native, tmp_path):
    recorded(native)
    raw = json.loads((native.directory / "capture_project.json").read_bytes())
    for name in (
        "input_level_dbu",
        "output_level_dbu",
        "alignment_lead_samples",
        "alignment_reference",
        "created_with_version",
        "capture_level_dbfs",
    ):
        raw.pop(name, None)
    raw["user_metadata"] = {}
    (native.directory / "capture_project.json").write_text(json.dumps(raw))
    review = capture_merge.preview([native.directory])
    assert not review.rows[0]["issues"]
    assert review.rows[0]["warnings"]
    imported = capture_merge.apply(
        review, tmp_path / "copy", selected=["0:0"], confirmed=True
    )
    assert imported.project.input_level_dbu is None
    assert imported.project.created_with_version is None
    assert imported.project.capture_level_dbfs is None
    assert imported.project.alignment_reference is None
    assert imported.project.alignment_lead_samples is None
    assert len(build_data_config(imported.project)["train"]) == 1
    assert imported.project.entries[0].status == "captured"
    assert imported.project.entries[0].user_metadata["sly_manager"]["import_warnings"]


def test_merge_into_pending_slot_is_deduplicated_and_split_preserved(native, tmp_path):
    recorded(native, 6)
    copied = capture_merge.apply(
        capture_merge.preview([native.directory]), tmp_path / "copy", confirmed=True
    )
    review = capture_merge.preview([native.directory], copied)
    assert review.summary()["duplicate"] == 1
    with pytest.raises(ValueError, match="duplicate"):
        capture_merge.apply(review, copied.directory, selected=["0:0"], confirmed=True)


@pytest.mark.parametrize(
    "field,value",
    [
        ("capture_level_dbfs", -12),
        ("input_level_dbu", 12),
        ("alignment_lead_samples", 5),
    ],
)
def test_incompatible_native_context_is_quarantined(native, tmp_path, field, value):
    recorded(native)
    source = capture_merge.inspect_source(native.directory)
    raw = copy.deepcopy(source.raw)
    raw[field] = value
    other = copy.copy(source)
    other.raw = raw
    other.facts = raw
    assert capture_merge.context_issues(other, source)


def test_source_change_since_preview_aborts(native, tmp_path):
    recorded(native)
    review = capture_merge.preview([native.directory])
    (native.directory / "changed.json").write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        capture_merge.apply(review, tmp_path / "copy", confirmed=True)
    assert not (tmp_path / "copy").exists()


def test_native_static_tail_validation_export_is_preserved(native):
    entry = recorded(native)
    native.project.capture_type = "static"
    entry = native.project.entries[0]
    entry.capture_id = "static-one"
    entry.capture_name = "One"
    entry.validation_from_tail = True
    data = build_data_config(native.project)
    assert data["validation"][0]["start_seconds"] == -9
    assert data["train"][0]["stop_seconds"] == -9


def test_native_control_dialog_exposes_custom_values(qapp):
    from paranam.widgets import ControlDialog

    dialog = ControlDialog(control=KnobSpec("Gain", 6, 10, allowed_values=VALUES))
    assert "6.5" in dialog.custom_values.text()
    dialog._accept()
    assert dialog.result_control.allowed_values == VALUES
    dialog.close()


def test_native_wizard_keeps_pages_esr_and_queue_and_adds_manager(window, native):
    from PySide6.QtWidgets import QPushButton

    window._attach(native)
    from paranam.capture_tracker_ui import CaptureTrackerPage

    assert window.pages.count() == 10

    from PySide6.QtWidgets import QScrollArea

    tracker_container = window.pages.widget(9)

    assert isinstance(tracker_container, QScrollArea)

    trackers = tracker_container.findChildren(
        CaptureTrackerPage
    )

    assert len(trackers) == 1, (
        "Expected exactly one CaptureTrackerPage "
        "inside the tenth wizard page"
    )
    assert window.queue_controller is not None
    labels = {b.text() for b in window.sly_toolbar.findChildren(QPushButton)}
    assert {
        "Add Capture",
        "Extend Grid",
        "Generate Missing",
        "Import",
        "Recapture",
        "Exclude",
        "Include",
        "Delete",
    } == labels
    assert callable(window._sly_missing)
    assert window.scene is not None


def test_queue_snapshot_freezes_imported_input_paths(native, tmp_path):
    from paranam.training_queue import snapshot_workspace

    recorded(native)
    imported = capture_merge.apply(
        capture_merge.preview([native.directory]), tmp_path / "imported", confirmed=True
    )
    frozen = snapshot_workspace(imported, tmp_path / "queue", editable=True)
    entry = frozen.project.entries[0]
    assert entry.capture_input.startswith("inputs/imported-")
    assert (frozen.directory / entry.capture_input).is_file()
    assert (frozen.directory / entry.y_path).is_file()
    assert (
        build_data_config(frozen.project)["train"][0]["x_path"] == entry.capture_input
    )


def test_raw_manifest_uses_copied_native_playback_and_keeps_original(native, tmp_path):
    entry = recorded(native)
    raw = native.directory / "captures_raw"
    raw.mkdir()
    for name in ("raw.wav", "lb.wav", "played.wav", "main.wav"):
        sf.write(raw / name, np.ones(4096) * 0.1, 48000, subtype="FLOAT")
    record = {
        "y_path": entry.y_path,
        "raw": "raw.wav",
        "raw_loopback": "lb.wav",
        "playback": "played.wav",
        "main_playback": "main.wav",
        "preamble_samples": 128,
    }
    (raw / "manifest.json").write_text(json.dumps({"captures": [record]}))
    before = capture_merge.inventory(native.directory)
    imported = capture_merge.apply(
        capture_merge.preview([native.directory]), tmp_path / "copy", confirmed=True
    )
    copied = json.loads(
        (imported.directory / "captures_raw/manifest.json").read_text()
    )["captures"][0]
    assert copied["y_path"] == imported.project.entries[0].y_path
    for name in ("raw", "raw_loopback", "playback", "main_playback"):
        assert (imported.directory / "captures_raw" / copied[name]).read_bytes() == (
            raw / record[name]
        ).read_bytes()
    assert capture_merge.inventory(native.directory) == before


def test_native_switch_only_validation_is_not_dropped_as_a_duplicate(native, tmp_path):
    switch = SwitchSpec("Channel", ("Clean", "Lead"), option_indices=(1, 0))
    native.project.knobs = [KnobModel.from_knob_spec(switch)]
    native.draft_controls = [switch.to_dict()]
    native.save()
    manager = CaptureManager(native)
    entries = manager.add(
        [("train", {"Channel": "Clean"}), ("validation", {"Channel": "Clean"})]
    )
    for entry in entries:
        (native.directory / entry.y_path).parent.mkdir(exist_ok=True)
        sf.write(
            native.directory / entry.y_path, np.ones(1024) * 0.1, 48000, subtype="FLOAT"
        )
        entry.status, entry.delay = "captured", -1
    native.save()
    review = capture_merge.preview([native.directory])
    assert review.summary()["compatible"] == 2
    imported = capture_merge.apply(review, tmp_path / "copy", confirmed=True)
    data = build_data_config(imported.project)
    assert len(data["train"]) == len(data["validation"]) == 1
    assert data["train"][0]["params"] == data["validation"][0]["params"]


@pytest.mark.parametrize(
    "flags", [{"clean_volume": True}, {"mute_at_max": True}, {"mute_at_min": True}]
)
def test_native_endpoint_workflows_require_their_declared_positions(flags):
    with pytest.raises(ValueError, match="Custom Values"):
        KnobSpec("Volume", 0, 10, allowed_values=[2, 5, 8], **flags)


def test_explicit_verified_facts_enable_legacy_import_without_source_writes(
    native, tmp_path
):
    recorded(native)
    raw = json.loads((native.directory / "capture_project.json").read_bytes())
    raw.pop("input_level_dbu")
    raw["user_metadata"].pop("fixed_settings")
    (native.directory / "capture_project.json").write_text(json.dumps(raw))
    before = capture_merge.inventory(native.directory)
    facts = {
        str(native.directory.resolve()): {
            "input_level_dbu": 18,
            "fixed_settings": {"description": "TriAxis preset 1"},
        }
    }
    review = capture_merge.preview([native.directory], verified=facts)
    assert review.summary()["compatible"] == 1
    copied = capture_merge.apply(review, tmp_path / "copy", confirmed=True)
    assert copied.project.input_level_dbu == 18
    assert len(copied.project.captured_entries()) == 1
    assert capture_merge.inventory(native.directory) == before
    with pytest.raises(ValueError, match="contradicts"):
        capture_merge.preview(
            [native.directory],
            verified={str(native.directory.resolve()): {"output_level_dbu": 12}},
        )


def test_review_summary_tracks_selected_missing_captures(native):
    recorded(native)
    review = capture_merge.preview([native.directory])
    assert review.summary()["missing"] == 13
    assert review.summary(set())["missing"] == 14


def test_native_import_preserves_plan_identity_and_bundled_validation(
    workspace, tmp_path
):
    workspace.project.input_level_dbu = workspace.project.output_level_dbu = 18
    workspace.project.alignment_lead_samples = 4
    workspace.project.user_metadata["fixed_settings"] = {"description": "same rig"}
    workspace.save()
    assert not workspace.plan_changed()
    imported = capture_merge.apply(
        capture_merge.preview([workspace.directory]), tmp_path / "copy", confirmed=True
    )
    assert imported.project.train_input == "input_standard.wav"
    assert imported.validation_matches()
    assert not imported.plan_changed()


def test_excluding_native_validation_does_not_force_plan_regeneration(workspace):
    validation = next(e for e in workspace.project.entries if e.split == "validation")
    CaptureManager(workspace).set_state([validation.y_path], "excluded")
    assert not workspace.plan_changed()
    CaptureManager(workspace).set_state([validation.y_path], "included")
    assert not workspace.plan_changed()


def test_static_manager_excludes_and_deletes_whole_native_group(native):
    train = recorded(native)
    val = recorded(native, 9, "validation")
    native.project.capture_type = "static"
    native.preferences["capture_type"] = "static"
    for entry in native.project.entries:
        entry.capture_id = "one"
        entry.capture_name = "One"
    native.preferences["static_captures"] = [{"id": "one", "name": "One"}]
    native.save()
    manager = CaptureManager(native)
    manager.set_state([train.y_path], "excluded")
    assert not native.training_capture_entries()
    manager.set_state([train.y_path], "included")
    assert len(native.training_capture_entries()) == 2
    manager.delete([train.y_path], confirmed=True)
    assert not native.project.entries
    assert (native.directory / train.y_path).exists() and (
        native.directory / val.y_path
    ).exists()


def test_queue_snapshot_ignores_an_excluded_missing_recording(native, tmp_path):
    from paranam.training_queue import snapshot_workspace

    good = recorded(native)
    missing = recorded(native, 7, channel="Lead")
    CaptureManager(native).set_state([missing.y_path], "excluded")
    (native.directory / missing.y_path).unlink()
    frozen = snapshot_workspace(native, tmp_path / "queue", editable=True)
    rows = build_data_config(frozen.project)["train"]
    assert len(rows) == 1
    assert (frozen.directory / rows[0]["y_path"]).is_file()


def test_training_ready_requires_held_out_validation_after_exclusion(workspace):
    for entry in workspace.project.entries:
        path = workspace.directory / entry.y_path
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"unit-test recording placeholder")
        entry.status = "captured"
    workspace.save()
    assert workspace.training_ready()
    validation = next(e for e in workspace.project.entries if e.split == "validation")
    CaptureManager(workspace).set_state([validation.y_path], "excluded")
    assert not workspace.training_ready()


def test_linear_volume_is_not_a_neural_capture_dimension(native):
    volume = KnobSpec("Volume", 0, 10, step=1, clean_volume=True)
    native.project.knobs.append(KnobModel.from_knob_spec(volume))
    native.draft_controls = [c.to_dict() for c in native.project.control_specs()]
    native.save()
    manager = CaptureManager(native)
    assert len(manager.missing()) == 14
    assert all(row["params"]["Volume"] == 10 for row in manager.missing())
    with pytest.raises(ValueError, match="Linear volume"):
        manager.add([("train", {"Gain": 6, "Channel": "Clean", "Volume": 5})])


def test_gain_calibration_rows_do_not_count_as_neural_captures(native):
    native.project.entries.append(
        CaptureEntryModel(
            index=0,
            split="gain",
            params={"Gain": 6, "Channel": "Clean"},
            y_path="gain.wav",
            status="captured",
        )
    )
    assert len(CaptureManager(native).missing()) == 14


def unknown_merge_fixture(native, tmp_path):
    entry = recorded(native)
    entry.qa.impulse_detected = True
    native.save()
    target = capture_merge.apply(
        capture_merge.preview([native.directory]), tmp_path / "target", confirmed=True
    )
    entry.params["Gain"] = 7.0
    native.project.input_level_dbu = None
    native.project.user_metadata.pop("fixed_settings")
    native.save()
    return target, entry


def merge_approval():
    return {
        "hardware_unchanged": True,
        "alignment_verified": True,
        "note": "Same TriAxis preset and cabling; saved impulse/end timing verified.",
    }


def test_unknown_merge_requires_documented_review(native, tmp_path):
    target, entry = unknown_merge_fixture(native, tmp_path)
    review = capture_merge.preview([native.directory], target)
    assert review.rows[0]["kind"] == "excluded"
    assert review.rows[0]["warnings"]
    with pytest.raises(ValueError, match="Manual review"):
        capture_merge.preview([native.directory], target, manual_review={"note": ""})
    approved = capture_merge.preview(
        [native.directory], target, manual_review=merge_approval()
    )
    assert approved.rows[0]["kind"] == "compatible"
    merged = capture_merge.apply(approved, target.directory, confirmed=True)
    assert len(merged.project.captured_entries()) == 2
    imported = merged.project.entries[-1]
    assert imported.user_metadata["sly_manager"]["manual_review"] == merge_approval()
    assert imported.user_metadata["sly_manager"]["original_entry"] is not None
    receipt = (
        target.directory
        / Path(imported.user_metadata["sly_manager"]["archive"]).parent
        / "review.json"
    )
    assert json.loads(receipt.read_text())["manual_review"]["note"]
    assert (
        json.loads((native.directory / "capture_project.json").read_text())[
            "input_level_dbu"
        ]
        is None
    )


@pytest.mark.parametrize("failure", ["timing", "calibration", "destination_timing"])
def test_manual_approval_never_bypasses_invalid_or_incompatible(
    native, tmp_path, failure
):
    target, entry = unknown_merge_fixture(native, tmp_path)
    if failure == "timing":
        entry.qa.end_timing_detected = False
    elif failure == "calibration":
        native.project.output_level_dbu = 12
    else:
        target.project.entries[0].qa.impulse_detected = False
        target.save()
    native.save()
    review = capture_merge.preview(
        [native.directory], target, manual_review=merge_approval()
    )
    assert review.rows[0]["kind"] == "excluded"
    assert review.rows[0]["issues"]
    result = capture_merge.apply(
        review, target.directory, selected=["0:0"], confirmed=True
    )
    assert len(result.project.captured_entries()) == 1


def test_complete_import_preserves_original_states_and_splits(native, tmp_path):
    first = recorded(native, 6)
    second = recorded(native, 7, split="validation")
    third = CaptureManager(native).add([("train", {"Gain": 8, "Channel": "Clean"})])[0]
    CaptureManager(native).set_state([first.y_path], "excluded")
    CaptureManager(native).set_state([third.y_path], "skipped")
    native.project.input_level_dbu = None
    native.save()
    review = capture_merge.preview([native.directory])
    imported = capture_merge.apply(review, tmp_path / "states", confirmed=True)
    assert [
        (e.status, e.split, capture_state(e)) for e in imported.project.entries
    ] == [
        ("captured", "train", "excluded"),
        ("captured", "validation", "captured"),
        ("pending", "train", "skipped"),
    ]
    assert len(imported.project.captured_entries()) == 1


def test_complete_import_keeps_invalid_audio_but_blocks_dataset(native, tmp_path):
    entry = recorded(native)
    entry.qa.end_timing_detected = False
    native.save()
    review = capture_merge.preview([native.directory])
    assert review.rows[0]["kind"] == "excluded"
    imported = capture_merge.apply(review, tmp_path / "invalid", confirmed=True)
    assert len(imported.project.entries) == 1
    assert (imported.directory / imported.project.entries[0].y_path).is_file()
    assert imported.project.entries[0].status == "captured"
    assert not imported.project.captured_entries()


def test_visible_sly_toolbar_counts_and_plan_grid_preserve_entries(
    window, native, monkeypatch
):
    def unexpected_error(message):
        raise AssertionError(str(message))

    monkeypatch.setattr(window, "notify_error", unexpected_error)
    entry = recorded(native)
    original = [e.model_dump() for e in native.project.entries]
    window._attach(native)
    window.navigate(1)
    window.select_control(0)
    assert not window.control_custom_values.isHidden()
    assert "6.5" in window.control_custom_values.text()
    window.control_custom_values.setText("6, 6.25, 7, 8, 9, 10")
    window.save_control()
    assert 6.25 in native.project.control_specs()[0].allowed_values
    assert 7.5 in native.project.control_specs()[0].allowed_values
    assert [e.model_dump() for e in native.project.entries] == original
    assert "Existing: 1 recorded" in window.sly_capture_counts.text()
    assert "Additional combinations:" in window.sly_capture_counts.text()
    assert window.windowTitle() == "ParaNAM Trainer SLY 0.8.6-SLY.2.2"
    window.pages.setCurrentIndex(2)
    assert not window.sly_toolbar.isHidden()
    assert window.capture_table.parentWidget().layout().indexOf(
        window.sly_toolbar
    ) < window.capture_table.parentWidget().layout().indexOf(window.capture_table)
    window.capture_table.selectRow(0)
    window.update_enabled()
    assert window.sly_capture_buttons["Recapture"].isEnabled()
    window.capture_table.clearSelection()
    assert not window.sly_capture_buttons["Delete"].isEnabled()


def test_successful_import_opens_its_new_copy(window, native, tmp_path, monkeypatch):
    from paranam import sly_capture_ui
    from PySide6.QtWidgets import QDialog

    recorded(native)
    destination = tmp_path / "auto-open-copy"
    paths = iter([str(native.directory), str(destination)])
    monkeypatch.setattr(
        sly_capture_ui.QFileDialog, "getExistingDirectory", lambda *a: next(paths)
    )

    class ReviewDialog:
        def __init__(self, rows, *args):
            self.rows = rows

        def exec(self):
            return QDialog.DialogCode.Accepted

        def selected(self):
            return [row for row in self.rows if row["checked"]]

    monkeypatch.setattr(sly_capture_ui, "CaptureReviewDialog", ReviewDialog)
    opened = []
    monkeypatch.setattr(window, "open_project", lambda path: opened.append(path))
    window._sly_import(new=True)
    assert opened == [destination]
    assert (destination / "capture_project.json").is_file()


def test_plan_grid_enrichment_does_not_request_regeneration(
    window, workspace, monkeypatch
):
    window._attach(workspace)
    assert not workspace.plan_changed()
    original = [entry.model_dump() for entry in workspace.project.entries]
    window.select_control(0)
    window.control_custom_values.setText("0, 0.25, 5, 10")
    window.save_control()
    assert 0.25 in workspace.project.control_specs()[0].allowed_values
    assert [entry.model_dump() for entry in workspace.project.entries] == original
    assert not workspace.plan_changed()

    def forbidden_plan():
        raise AssertionError("Grid extension must not regenerate the existing plan")

    monkeypatch.setattr(window, "apply_plan", forbidden_plan)
    window.navigate(2)
    assert window.pages.currentIndex() == 2


def test_native_export_picker_defaults_to_central_folder(window, tmp_path, monkeypatch):
    from paranam import ui_preferences

    root = tmp_path / "central"
    monkeypatch.setenv("PARANAM_SLY_DATA_ROOT", str(root))
    defaults = []
    monkeypatch.setattr(
        ui_preferences.QFileDialog,
        "getSaveFileName",
        lambda parent, title, default, filter: (defaults.append(default) or ("", "")),
    )
    window.choose_save_file("Export best PNAM", tmp_path / "job" / "Lead.pnam", "PNAM")
    assert Path(defaults[-1]) == root / "Exports" / "PNAM" / "Lead.pnam"
    window.choose_save_file("Export best NAM", tmp_path / "job" / "Static.nam", "NAM")
    assert Path(defaults[-1]) == root / "Exports" / "NAM" / "Static.nam"
