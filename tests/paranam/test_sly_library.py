"""Shared references and exports without touching source audio."""

import json
import pytest
from paranam.sly_library import CaptureLibrary, sha256


def project(tmp_path):
    root = tmp_path / "original"
    root.mkdir()
    (root / "recording.wav").write_bytes(b"synthetic audio bytes")
    metadata = {
        "version": 1,
        "entries": [
            {
                "status": "captured",
                "split": "train",
                "params": {"Gain": 6},
                "y_path": "recording.wav",
            },
            {
                "status": "captured",
                "split": "validation",
                "params": {"Gain": 7},
                "y_path": "recording.wav",
            },
        ],
    }
    (root / "capture_project.json").write_text(json.dumps(metadata))
    return root


def test_reference_recipes_share_audio_and_keep_distinct_provenance(tmp_path):
    source = project(tmp_path)
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    library = CaptureLibrary(tmp_path / "central")
    captures = library.register_project(source)
    assert library.register_project(source) == captures
    data = library.read()
    assert len(data["assets"]) == 1 and len(data["captures"]) == 2
    a = library.create_selection("Project A", captures)
    b = library.create_selection("Project B", captures[:1])
    assert a != b and a.is_file() and b.is_file()
    assert library.resolve(captures[0]) == source / "recording.wav"
    assert not list(library.root.rglob("*.wav"))
    assert {p.name: p.read_bytes() for p in source.iterdir()} == before
    assert (
        json.loads(a.read_text())["captures"][0]["original_entry"]["split"] == "train"
    )


def test_library_detects_changed_or_missing_original_and_rejects_selection(tmp_path):
    source = project(tmp_path)
    library = CaptureLibrary(tmp_path / "central")
    capture = library.register_project(source)[0]
    (source / "recording.wav").write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        library.resolve(capture)
    with pytest.raises(ValueError, match="integrity"):
        library.create_selection("Unsafe", [capture])
    assert not list((library.catalog.parent / "selections").iterdir())


def test_central_exports_deduplicate_and_refuse_corrupted_target(tmp_path):
    library = CaptureLibrary(tmp_path / "central")
    a, b = tmp_path / "one.pnam", tmp_path / "two.pnam"
    a.write_bytes(b"{model: valid original bytes}")
    b.write_bytes(a.read_bytes())
    target = library.register_export(a)
    assert library.register_export(b) == target
    assert len(list(target.parent.iterdir())) == 1
    assert target.read_bytes() == a.read_bytes()
    target.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="integrity"):
        library.register_export(a)
    assert b.read_bytes() == a.read_bytes()


def test_library_rejects_paths_outside_original_project(tmp_path):
    source = project(tmp_path)
    raw = json.loads((source / "capture_project.json").read_text())
    raw["entries"][0]["y_path"] = "../other.wav"
    (source / "capture_project.json").write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="inside"):
        CaptureLibrary(tmp_path / "central").register_project(source)
