import json
import shutil
from pathlib import Path
import pytest
import soundfile as sf
from tests.paranam.test_sly_capture_manager import native, recorded
from tests.paranam.test_virtual_reamp import IDENTITY
from paranam.virtual_project_migration import (
    migrate_project,
    validate_project,
    inventory,
)
from paranam.sly_library import sha256
from nam.capture.export import build_data_config


def completed_without_rendering(native, *, absolute=False):
    entry = recorded(native)
    original = entry.model_dump(mode="json")
    input_name = native.project.train_input
    original["capture_input"] = input_name
    if absolute:
        native.project.train_input = str(native.directory / input_name)
        entry.capture_input = str(native.directory / input_name)
        native.preferences["custom_input"] = str(native.directory / input_name)
    native.save()
    (native.directory / "data.json").write_text(
        json.dumps(build_data_config(native.project))
    )
    fingerprint = sha256(IDENTITY)
    models = native.directory / "virtual_models"
    models.mkdir()
    shutil.copy2(IDENTITY, models / (fingerprint + ".nam"))
    info = sf.info(native.directory / entry.y_path)
    job = {
        "status": "complete",
        "config": {
            "source": str(native.directory.parent / "raw-source"),
            "source_files": {input_name: sha256(native.directory / input_name)},
            "stages": [{"model": str(IDENTITY), "sha256": fingerprint}],
        },
        "completed": {
            "0": {
                "output": entry.y_path,
                "receipt": {
                    "output_sha256": sha256(native.directory / entry.y_path),
                    "source_entry": original,
                    "frames": info.frames,
                    "sample_rate": info.samplerate,
                },
            }
        },
        "project_files": {
            name: sha256(native.directory / name)
            for name in ("capture_project.json", "paranam.json", "data.json")
        },
    }
    (native.directory / "virtual-reamp-job.json").write_text(json.dumps(job))


@pytest.mark.parametrize("absolute", [False, True])
def test_copy_migration_preserves_wavs_originals_and_rebases_internal_paths(
    native, tmp_path, absolute
):
    completed_without_rendering(native, absolute=absolute)
    before = inventory(native.directory)
    destination = tmp_path / "PNAM" / "derived"
    result = migrate_project(native.directory, destination, expected_count=1)
    assert inventory(native.directory) == before
    assert result["original_retained"] and result["validation"]["captures"] == 1
    assert validate_project(destination, expected_count=1)["splits"] == {"train": 1}
    for name, fingerprint in before.items():
        if name.endswith(".wav"):
            assert sha256(destination / name) == fingerprint
    if absolute:
        raw = json.loads((destination / "capture_project.json").read_text())
        assert raw["train_input"].startswith(str(destination))
        assert not raw["train_input"].startswith(str(native.directory))
        assert "capture_project.json" in result["rewritten_json"]
    else:
        assert result["rewritten_json"] == []


def test_migration_refuses_corrupt_audio_or_existing_destination(native, tmp_path):
    completed_without_rendering(native)
    destination = tmp_path / "existing"
    destination.mkdir()
    (destination / "keep.txt").write_text("keep")
    with pytest.raises(ValueError, match="exists"):
        migrate_project(native.directory, destination)
    (native.directory / native.project.entries[0].y_path).write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="integrity"):
        migrate_project(native.directory, tmp_path / "copy")
    assert (destination / "keep.txt").read_text() == "keep"
    assert not (tmp_path / "copy").exists()
