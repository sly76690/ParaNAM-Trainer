import json
import os
import shutil
import hashlib
from pathlib import Path

import pytest

from paranam import storage
from paranam import storage_relocation as relocation
from paranam.sly_library import CaptureLibrary, default_data_root, sha256


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "PARANAM_STORAGE_CONFIG", str(tmp_path / "settings" / "storage.json")
    )
    monkeypatch.delenv("PARANAM_SLY_DATA_ROOT", raising=False)


def test_profiles(tmp_path, monkeypatch):
    assert default_data_root() == Path.home() / "Documents/ParaNAM Trainer SLY"
    monkeypatch.setenv("PARANAM_SLY_DATA_ROOT", str(tmp_path))
    assert default_data_root() == tmp_path
    custom = tmp_path / "Projet Été"
    custom.mkdir()
    storage.save(
        storage.Profile("Studio", "Hybrid", str(tmp_path), {"projects": str(custom)})
    )
    storage.save(storage.Profile("Road", "External", str(custom)))
    name, items = storage.profiles()
    assert name == "Road"
    assert items["Studio"].path("projects") == custom
    assert not (custom / "CaptureLibrary").exists()


@pytest.fixture
def rig(tmp_path):
    source = tmp_path / "old"
    dest = tmp_path / "nouvelles prises"
    dest.mkdir()
    project = source / "Été"
    project.mkdir(parents=True)
    (project / "a.wav").write_bytes(b"synthetic A")
    (project / "capture_project.json").write_text(
        json.dumps(
            dict(
                version=1,
                entries=[
                    dict(status="captured", params={"Gain": gain}, y_path="a.wav")
                    for gain in (3, 5)
                ],
            )
        )
    )
    lib = CaptureLibrary(tmp_path / "library")
    ids = lib.register_project(project)
    selection = lib.create_selection("Two settings", ids)
    return lib, source, dest, ids, selection


@pytest.mark.parametrize("copy", [False, True])
def test_move_restore_and_repeat(rig, copy):
    lib, source, dest, ids, sel = rig
    raw, recipe = lib.read_bytes(), sel.read_bytes()
    if not copy:
        shutil.copytree(source, dest, dirs_exist_ok=True)
    target = dest / "Été" / "a.wav"
    before = target.stat() if target.exists() else None
    plan = relocation.build(
        lib, [(source, dest)], "Copy & Relocate" if copy else "Relocation Only"
    )
    assert not plan.errors
    history = relocation.apply(lib, plan, confirmed=True)
    assert (history / "before.json").read_bytes() == raw
    assert not relocation.build(lib, [(source, dest)]).changes
    assert lib.register_project(dest / "Été") == ids
    source.rename(source.with_name("offline"))
    assert [lib.resolve(i) for i in ids] == [target, target]
    assert sel.read_bytes() == recipe
    assert len(lib.read()["assets"]) == 1
    if before:
        assert target.stat().st_ino == before.st_ino
        assert target.stat().st_mtime_ns == before.st_mtime_ns
    relocation.restore(lib, history, confirmed=True)
    assert lib.read_bytes() == raw


def test_scenario_with_legacy_ids(tmp_path):
    lib = CaptureLibrary(tmp_path / "catalogue")
    pairs = [
        (tmp_path / "old A", tmp_path / "new A"),
        (tmp_path / "old B", tmp_path / "new B"),
    ]
    data = dict(version=1, assets={}, projects={}, captures={}, exports={})
    for i in range(3):
        old, new = pairs[int(i == 2)]
        base = old / f"project{i}"
        base.mkdir(parents=True)
        entries = []
        for j in range(25):
            p = base / f"take{j}.wav"
            p.write_bytes(f"signal {(i%2)*25+j}".encode())
            digest = sha256(p)
            data["assets"].setdefault(digest, {"locations": []})["locations"].append(
                str(p)
            )
            entries.append(dict(y_path=p.name, status="captured", params={"Gain": j}))
        metadata = dict(version=1, entries=entries)
        payload = json.dumps(metadata).encode()
        (base / "capture_project.json").write_bytes(payload)
        pid = hashlib.sha256(os.fsencode(base) + payload).hexdigest()
        data["projects"][pid] = dict(
            directory=str(base),
            metadata=metadata,
            metadata_sha256=hashlib.sha256(payload).hexdigest(),
        )
        for j, entry in enumerate(entries):
            data["captures"][f"{pid}:{j}"] = dict(
                project=pid, asset=sha256(base / entry["y_path"]), original_entry=entry
            )
        shutil.copytree(base, new / base.name)
    lib.initialize()
    lib._write(lib.catalog, data)
    result = relocation.inspect(lib)
    assert [
        result[k] for k in ("projects", "captures", "assets", "references", "valid")
    ] == [3, 75, 50, 75, 75]
    plan = relocation.build(lib, pairs)
    assert not plan.errors
    relocation.apply(lib, plan, confirmed=True)
    for old, new in pairs:
        old.rename(old.with_suffix(".offline"))
    assert lib.read()["captures"] == data["captures"]
    assert relocation.inspect(lib)["valid"] == 75
    for identity, cap in data["captures"].items():
        assert sha256(lib.resolve(identity)) == cap["asset"]


def test_failures_leave_index_unchanged(rig, monkeypatch):
    lib, source, dest, ids, _ = rig
    before = lib.read_bytes()
    missing = relocation.build(lib, [(source, dest)])
    assert missing.errors
    with pytest.raises(ValueError):
        relocation.apply(lib, missing, confirmed=True)
    shutil.copytree(source, dest, dirs_exist_ok=True)
    plan = relocation.build(lib, [(source, dest)])
    with pytest.raises(InterruptedError):
        relocation.apply(lib, plan, confirmed=True, cancel=lambda: True)
    with pytest.raises(ValueError):
        relocation.apply(lib, plan)
    (dest / "Été" / "a.wav").write_bytes(b"incorrect")
    assert relocation.build(lib, [(source, dest)]).errors
    with pytest.raises(ValueError):
        relocation.apply(lib, plan, confirmed=True)
    assert lib.read_bytes() == before
    lib.catalog.write_bytes(before + b" ")
    with pytest.raises(ValueError, match="changed"):
        relocation.apply(lib, plan, confirmed=True)
    with pytest.raises(ValueError, match="unavailable"):
        relocation.build(lib, [(source, dest / "absent")])
    assert not lib.catalog.with_suffix(".lock").exists()


def test_restore_refuses_later_edit(rig):
    lib, source, dest, _, _ = rig
    history = relocation.apply(
        lib, relocation.build(lib, [(source, dest)], "Copy & Relocate"), confirmed=True
    )
    before = lib.read_bytes() + b" "
    lib.catalog.write_bytes(before)
    with pytest.raises(ValueError, match="changed"):
        relocation.restore(lib, history, confirmed=True)
    assert lib.read_bytes() == before


def test_alternate_portable_path_and_traversal(rig):
    lib, source, dest, ids, _ = rig
    data = lib.read()
    asset = next(iter(data["assets"].values()))
    value = asset["locations"][0]
    asset["portable"] = {value: ["projects", "Été/a.wav"]}
    lib.profile.paths["projects"] = str(dest / "absent")
    lib.profile.alternatives["projects"] = [str(dest)]
    shutil.copytree(source, dest, dirs_exist_ok=True)
    source.rename(source.with_suffix(".offline"))
    lib._write(lib.catalog, data)
    assert lib.resolve(ids[0]) == dest / "Été/a.wav"
    assert relocation.inspect(lib)["rows"][0]["alternative"]
    asset["portable"][value] = ["projects", "../escape"]
    lib._write(lib.catalog, data)
    with pytest.raises(ValueError, match="outside"):
        lib.resolve(ids[0])


def test_mount_disappears(tmp_path):
    mount = tmp_path / "mount"
    mount.mkdir()
    storage.save(storage.Profile("Remote", "Network", str(tmp_path)))
    with pytest.raises(OSError, match="offline"):
        storage.guarded(mount / "catalogue", [str(mount)])
    with pytest.raises(FileNotFoundError):
        CaptureLibrary().read()
    assert not (tmp_path / "CaptureLibrary").exists()


def test_copy_failure_and_readonly(rig, monkeypatch):
    lib, source, dest, _, _ = rig
    raw = lib.read_bytes()
    with monkeypatch.context() as m:
        m.setattr(os, "access", lambda *a: False)
        assert relocation.build(lib, [(source, dest)], "Copy & Relocate").errors
    plan = relocation.build(lib, [(source, dest)], "Copy & Relocate")

    def fail(*args):
        raise OSError("disconnected")

    monkeypatch.setattr(os, "link", fail)
    with pytest.raises(OSError, match="disconnected"):
        relocation.apply(lib, plan, confirmed=True)
    assert lib.read_bytes() == raw
    assert not list(dest.rglob("*.wav"))
    assert list(relocation.journal(lib).glob("*/before.json"))


def test_dialog_opens_with_existing_catalogue(rig, qapp):
    from paranam.storage_ui import StorageDialog

    lib, *_ = rig
    storage.save(storage.Profile("Test", "Local", str(lib.root)))
    dialog = StorageDialog()
    assert dialog.tabs.count() == 4
    assert not dialog.commit.isEnabled()
    dialog.inspect()
    from time import monotonic

    end = monotonic() + 10
    while dialog.worker and monotonic() < end:
        qapp.processEvents()
    assert dialog.worker is None
    assert '"valid": 1' in dialog.status.text()
    dialog.close()
