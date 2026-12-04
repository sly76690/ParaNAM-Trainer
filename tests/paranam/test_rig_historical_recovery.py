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


def test_historical_variable_alias_excluded(tmp_path):

    import json

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    data = {
        "name": "Historical alias test",
        "knobs": [
            {"name": "Gain"},
            {"name": "Lead2"},
        ],
        "user_metadata": {
            "notes": (
                "Gain: 8.0\n"
                "Lead 2 Drive: 7.0\n"
                "Bass: 5.5"
            ),
        },
    }

    path = tmp_path / "capture_project.json"
    path.write_text(json.dumps(data))

    before = path.read_bytes()

    result = recover_historical_context(
        tmp_path,
        ["Gain", "Lead 2 Drive", "Bass"],
        template_id="mesa_triaxis",
    )

    assert result["status"] == "review_required"

    assert {
        item["parameter"]: item["value"]
        for item in result["proposals"]
    } == {"Bass": 5.5}

    assert path.read_bytes() == before


def test_generic_aliases_not_assumed(tmp_path):

    import json

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    data = {
        "knobs": [{"name": "Lead2"}],
        "user_metadata": {
            "notes": "Lead 2 Drive: 7.0"
        },
    }

    (tmp_path / "capture_project.json").write_text(
        json.dumps(data)
    )

    result = recover_historical_context(
        tmp_path,
        ["Lead 2 Drive"],
        template_id="generic",
    )

    assert len(result["proposals"]) == 1

    assert not result["proposals"][0]["confirmed"]


def make_source_fixture(tmp_path):

    import json
    import shutil

    from paranam.rig_historical_recovery import sha256_file

    local = tmp_path / "local" / "Physical"
    central = tmp_path / "central" / "Physical"
    virtual = tmp_path / "virtual"

    (local / "captures").mkdir(parents=True)
    virtual.mkdir()

    source_data = {
        "name": "Physical",
        "knobs": [{"name": "Gain"}],
        "user_metadata": {
            "notes": "Bass: 5.5\nTreble: 4.5"
        },
    }

    (local / "capture_project.json").write_text(
        json.dumps(source_data)
    )

    (local / "captures" / "capture_001.wav").write_bytes(
        b"test capture content"
    )

    files = {
        name: sha256_file(local / name)
        for name in (
            "capture_project.json",
            "captures/capture_001.wav",
        )
    }

    shutil.copytree(local, central)

    virtual_data = {
        "name": "Virtual",
        "knobs": [{"name": "Gain"}],
        "user_metadata": {
            "virtual_reamp": {
                "source": str(local),
                "source_files": files,
            }
        },
    }

    (virtual / "capture_project.json").write_text(
        json.dumps(virtual_data)
    )

    return local, central, virtual


def test_equivalent_sources_prefer_central(tmp_path):

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    local, central, virtual = make_source_fixture(
        tmp_path
    )

    result = recover_historical_context(
        virtual,
        ["Bass"],
        search_roots=[central.parent],
    )

    assert result["status"] == "review_required"
    assert result["source"] == str(central.resolve())

    assert len(
        result["verification"]["equivalent_sources"]
    ) == 2

    assert result["proposals"][0]["value"] == 5.5
    assert not result["proposals"][0]["confirmed"]


def test_relocated_source_recovered(tmp_path):

    import shutil

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    local, central, virtual = make_source_fixture(
        tmp_path
    )

    shutil.rmtree(local)

    result = recover_historical_context(
        virtual,
        ["Bass"],
        search_roots=[central.parent],
    )

    assert result["status"] == "review_required"
    assert result["source"] == str(central.resolve())


def test_corrupt_central_source_rejected(tmp_path):

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    local, central, virtual = make_source_fixture(
        tmp_path
    )

    (central / "captures/capture_001.wav").write_bytes(
        b"corrupted content"
    )

    result = recover_historical_context(
        virtual,
        ["Bass"],
        search_roots=[central.parent],
    )

    assert result["status"] == "review_required"
    assert result["source"] == str(local.resolve())


def test_all_sources_corrupted_block_recovery(tmp_path):

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    local, central, virtual = make_source_fixture(
        tmp_path
    )

    for directory in (local, central):

        (
            directory / "captures/capture_001.wav"
        ).write_bytes(b"corrupted content")

    result = recover_historical_context(
        virtual,
        ["Bass"],
        search_roots=[central.parent],
    )

    assert result["status"] == "source_unverified"
    assert result["proposals"] == []


def test_exact_metadata_match_has_priority(tmp_path):

    import json

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    local, central, virtual = make_source_fixture(
        tmp_path
    )

    path = central / "capture_project.json"
    data = json.loads(path.read_text())

    data["user_metadata"]["notes"] = "Bass: 8.0"

    path.write_text(json.dumps(data))

    result = recover_historical_context(
        virtual,
        ["Bass"],
        search_roots=[central.parent],
    )

    assert result["status"] == "review_required"
    assert result["source"] == str(local.resolve())
    assert result["proposals"][0]["value"] == 5.5


def test_divergent_metadata_blocks_recovery(tmp_path):

    import json

    from paranam.rig_historical_recovery import (
        recover_historical_context,
    )

    local, central, virtual = make_source_fixture(
        tmp_path
    )

    for directory, bass in (
        (local, 4.0),
        (central, 8.0),
    ):

        path = directory / "capture_project.json"

        data = json.loads(path.read_text())

        data["user_metadata"]["notes"] = (
            f"Bass: {bass}"
        )

        path.write_text(json.dumps(data))

    result = recover_historical_context(
        virtual,
        ["Bass"],
        search_roots=[central.parent],
    )

    assert result["status"] == "ambiguous_source"
    assert result["proposals"] == []
