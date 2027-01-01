"""Integration tests using the real Capture Library."""

from copy import deepcopy
import json
import wave

import pytest

from nam.capture.project import CaptureEntryModel

from paranam.sly_library import (
    CaptureLibrary,
    sha256,
)

from paranam.progressive_integrity import (
    verify_library_capture,
)


@pytest.fixture
def environment(tmp_path):

    source = tmp_path / "source"
    source.mkdir()

    recording = source / "recording.wav"

    with wave.open(str(recording), "wb") as audio:

        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(48000)
        audio.writeframes(b"\x00\x00" * 480)

    entry = {
        "index": 0,
        "status": "captured",
        "split": "train",
        "params": {
            "Gain": 8.0,
            "Lead2": 7.0,
        },
        "y_path": "recording.wav",
    }

    metadata = {
        "version": 1,
        "entries": [entry],
    }

    (source / "capture_project.json").write_text(
        json.dumps(metadata)
    )

    library = CaptureLibrary(
        tmp_path / "library"
    )

    identity = library.register_project(source)[0]

    return library, identity, recording, entry


def test_output_integrity_verified(environment):

    library, identity, recording, entry = environment

    result = verify_library_capture(
        library, identity
    )

    assert result.status == "output_verified"
    assert result.recording_sha256 == sha256(recording)
    assert result.original_entry == entry
    assert not result.blockers


def test_expected_entry_verified(environment):

    library, identity, recording, entry = environment

    native = CaptureEntryModel.model_validate(entry)

    result = verify_library_capture(
        library,
        identity,
        expected_entry=native,
    )

    assert result.status == "output_verified"


def test_wrong_coordinates_rejected(environment):

    library, identity, recording, entry = environment

    native = CaptureEntryModel.model_validate(entry)
    native.params["Gain"] = 9.0

    result = verify_library_capture(
        library,
        identity,
        expected_entry=native,
    )

    assert result.status == "incompatible"


def test_wrong_split_rejected(environment):

    library, identity, recording, entry = environment

    native = CaptureEntryModel.model_validate(entry)
    native.split = "validation"

    result = verify_library_capture(
        library,
        identity,
        expected_entry=native,
    )

    assert result.status == "incompatible"


def test_corrupt_recording_rejected(environment):

    library, identity, recording, entry = environment

    recording.write_bytes(b"corrupted")

    result = verify_library_capture(
        library, identity
    )

    assert result.status == "incompatible"


def test_missing_recording_rejected(environment):

    library, identity, recording, entry = environment

    recording.unlink()

    result = verify_library_capture(
        library, identity
    )

    assert result.status == "incompatible"


def test_unknown_identity_rejected(environment):

    library, identity, recording, entry = environment

    result = verify_library_capture(
        library, "unknown:0"
    )

    assert result.status == "incompatible"


def test_changed_snapshot_rejected(environment):

    library, identity, recording, entry = environment

    with library._edit() as data:

        data["captures"][identity][
            "original_entry"
        ]["params"]["Gain"] = 6.0

    result = verify_library_capture(
        library, identity
    )

    assert result.status == "incompatible"
    assert any(
        "snapshot" in issue
        for issue in result.blockers
    )


def test_original_data_preserved(environment):

    library, identity, recording, entry = environment

    before_catalogue = library.read_bytes()
    before_audio = recording.read_bytes()

    project = recording.parent / "capture_project.json"
    before_project = project.read_bytes()

    verify_library_capture(
        library, identity
    )

    assert library.read_bytes() == before_catalogue
    assert recording.read_bytes() == before_audio
    assert project.read_bytes() == before_project


def test_returned_metadata_is_independent(environment):

    library, identity, recording, entry = environment

    before = deepcopy(library.read_existing())

    result = verify_library_capture(
        library, identity
    )

    result.original_entry["params"]["Gain"] = 10.0

    assert library.read_existing() == before
