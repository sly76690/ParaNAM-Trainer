"""Native Capture Tracker regression tests."""

from paranam.capture_tracker import capture_rows, summarize


def test_pending_project(workspace):
    result = summarize(workspace)

    assert result["total"] > 0
    assert result["completed"] == 0
    assert result["pending"] == result["total"]
    assert result["progress_percent"] == 0.0


def test_recorded_capture(workspace):
    entry = workspace.project.entries[0]
    path = workspace.directory / entry.y_path

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"synthetic test recording")
    entry.status = "captured"

    result = summarize(workspace)

    assert result["completed"] == 1
    assert result["captured"] == 1
    assert result["missing_files"] == 0


def test_missing_recording(workspace):
    entry = workspace.project.entries[0]
    entry.status = "captured"

    result = summarize(workspace)

    assert result["completed"] == 0
    assert result["missing_files"] == 1


def test_excluded_capture(workspace):
    entry = workspace.project.entries[0]
    entry.user_metadata["sly_manager"] = {
        "state": "excluded"
    }

    result = summarize(workspace)

    assert result["excluded"] == 1
    assert result["eligible"] == result["total"] - 1


def test_native_parameters_preserved(workspace):
    rows = capture_rows(workspace)

    for row, entry in zip(rows, workspace.project.entries):
        assert row["params"] == entry.params
        assert row["path"] == entry.y_path
        assert row["split"] == entry.split


def test_read_only(workspace):
    path = workspace.directory / "capture_project.json"
    before = path.read_bytes()

    capture_rows(workspace)
    summarize(workspace)

    assert path.read_bytes() == before
