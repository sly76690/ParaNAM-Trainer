import json
import os
import shutil
import hashlib
from pathlib import Path

import pytest

from paranam import storage
from paranam import storage_relocation as relocation
from paranam.sly_library import CaptureLibrary, default_data_root, sha256
from tests.paranam.test_sly_capture_manager import native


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

    monkeypatch.setattr(relocation, "publish_new", fail)
    with pytest.raises(OSError, match="disconnected"):
        relocation.apply(lib, plan, confirmed=True)
    assert lib.read_bytes() == raw
    assert not list(dest.rglob("*.wav"))
    assert list(relocation.journal(lib).glob("*/before.json"))


def test_dialog_opens_with_existing_catalogue(rig, qapp, monkeypatch):
    from paranam.storage_ui import StorageDialog

    lib, source, dest, ids, _ = rig
    storage.save(storage.Profile("Test", "Local", str(lib.root)))
    dialog = StorageDialog()
    assert dialog.tabs.count() == 4
    assert not dialog.commit.isEnabled()
    from time import monotonic

    def wait():
        end = monotonic() + 10
        while dialog.worker and monotonic() < end:
            qapp.processEvents()
        assert dialog.worker is None

    wait()
    dialog.inspect()
    wait()
    assert "valid: 1" in dialog.status.text()
    from PySide6.QtWidgets import QTableWidgetItem

    shutil.copytree(source, dest, dirs_exist_ok=True)
    dialog.map.insertRow(0)
    for col, root in enumerate((source, dest)):
        dialog.map.setItem(0, col, QTableWidgetItem(str(root)))
    dialog.analyze()
    wait()
    assert dialog.commit.isEnabled()
    monkeypatch.setattr(dialog, "confirm", lambda _: True)
    dialog.apply()
    wait()
    assert dialog.history.count() == 1
    assert lib.resolve(ids[0]).is_relative_to(dest)
    dialog.restore()
    wait()
    assert lib.resolve(ids[0]).is_relative_to(source)
    dialog.close()


def test_symlink_escape_is_rejected(rig, tmp_path):
    lib, source, dest, *_ = rig
    (dest / "Été").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="outside"):
        relocation.build(lib, [(source, dest)])


def test_native_project_opens_after_relocation(tmp_path, workspace):
    from paranam.workspace import Workspace

    # A native project's owned inputs and captured entries travel together.
    native = workspace.directory
    source = native.parent / "source"
    source.mkdir()
    native = native.rename(source / native.name)
    dest = tmp_path / "destination"
    dest.mkdir()
    library = CaptureLibrary(tmp_path / "central")
    library.register_project(native)
    plan = relocation.build(library, [(source, dest)], "Copy & Relocate")
    assert not plan.errors
    relocation.apply(library, plan, confirmed=True)
    source.rename(source.with_suffix(".offline"))
    reopened = Workspace(dest / native.name)
    assert reopened.project.name == workspace.project.name
    assert (reopened.directory / reopened.project.train_input).is_file()


def test_virtual_receipts_survive_catalogue_relocation(tmp_path, native):
    from tests.paranam.test_virtual_project_migration import completed_without_rendering
    from paranam.virtual_project_migration import validate_project

    # Use the same synthetic native rig as the virtual migration validator.
    source = tmp_path / "source"
    source.mkdir()
    from paranam.workspace import Workspace

    rig = Workspace(native.directory.rename(source / native.directory.name))
    completed_without_rendering(rig)
    dst = tmp_path / "new"
    shutil.copytree(source, dst)
    lib = CaptureLibrary(tmp_path / "central")
    ids = lib.register_project(rig.directory)
    plan = relocation.build(lib, [(source, dst)])
    relocation.apply(lib, plan, confirmed=True)
    source.rename(source.with_suffix(".offline"))
    moved = dst / rig.directory.name
    assert validate_project(moved)["captures"] == 1
    assert lib.resolve(ids[0]).is_relative_to(moved)


def test_failed_catalogue_replace_preserves_backup(rig, monkeypatch):
    lib, source, dest, *_ = rig
    shutil.copytree(source, dest, dirs_exist_ok=True)
    plan = relocation.build(lib, [(source, dest)])
    before = lib.read_bytes()
    write = storage.atomic_bytes

    def fail_catalogue(path, content):
        if path == lib.catalog:
            raise OSError("Connection lost")
        write(path, content)

    monkeypatch.setattr(storage, "atomic_bytes", fail_catalogue)
    with pytest.raises(OSError, match="Connection lost"):
        relocation.apply(lib, plan, confirmed=True)
    assert lib.read_bytes() == before
    (backup,) = relocation.journal(lib).glob("*/before.json")
    assert backup.read_bytes() == before
    assert (
        json.loads(backup.with_name("report.json").read_bytes())["status"]
        == "verify publication"
    )


def test_cancel_after_first_copy_never_publishes_index(rig):
    lib, source, dest, *_ = rig
    before = lib.read_bytes()
    plan = relocation.build(lib, [(source, dest)], "Copy & Relocate")

    def cancel():
        return (dest / "Été" / "a.wav").is_file()

    with pytest.raises(InterruptedError):
        relocation.apply(lib, plan, confirmed=True, cancel=cancel)
    assert lib.read_bytes() == before
    assert (source / "Été" / "a.wav").is_file()
    (report,) = relocation.journal(lib).glob("*/report.json")
    assert json.loads(report.read_bytes())["status"] == "aborted"
    relocation.apply(
        lib, relocation.build(lib, [(source, dest)], "Copy & Relocate"), confirmed=True
    )


def test_locked_catalogue_preserves_owner_lock(rig):
    lib, source, dest, *_ = rig
    shutil.copytree(source, dest, dirs_exist_ok=True)
    plan = relocation.build(lib, [(source, dest)])
    lock = lib.catalog.with_suffix(".lock")
    lock.write_text("another client")
    with pytest.raises(FileExistsError):
        relocation.apply(lib, plan, confirmed=True)
    assert lock.read_text() == "another client"


def test_identical_names_and_content_remain_distinct(rig):
    lib, source, dest, ids, _ = rig
    shutil.copytree(source, dest, dirs_exist_ok=True)
    other = lib.register_project(dest / "Été")
    assert set(other).isdisjoint(ids)
    assert len(lib.read()["projects"]) == 2


def test_corrupt_native_input_blocks_relocation(tmp_path, workspace):
    lib = CaptureLibrary(tmp_path / "central")
    source = tmp_path / "source"
    source.mkdir()
    project = workspace.directory.rename(source / workspace.directory.name)
    lib.register_project(project)
    destination = tmp_path / "destination"
    shutil.copytree(source, destination)
    (destination / project.name / workspace.project.train_input).write_bytes(b"corrupt")
    plan = relocation.build(lib, [(source, destination)])
    assert any("Incorrect SHA-256" in error for error in plan.errors)


def test_hybrid_library_remains_usable_when_other_volume_is_offline(
    rig, tmp_path, monkeypatch
):
    lib, source, _, ids, _ = rig
    offline = tmp_path / "offline"
    profile = storage.Profile(
        "Hybrid",
        "Hybrid",
        str(offline),
        {"library": str(lib.catalog.parent)},
        [str(offline)],
    )
    monkeypatch.setattr(storage, "active", lambda: profile)
    monkeypatch.setenv("PARANAM_SLY_DATA_ROOT", str(offline))
    hybrid = CaptureLibrary()
    assert hybrid.resolve(ids[0]) == source / "Été" / "a.wav"
    assert hybrid.create_selection("Still available", ids).is_file()
    assert not offline.exists()


def test_native_dataset_and_offline_input_bound_to_preview(tmp_path, workspace):
    lib = CaptureLibrary(tmp_path / "central")
    source = tmp_path / "source"
    source.mkdir()
    project = workspace.directory.rename(source / workspace.directory.name)
    (project / "data.json").write_text('{"train":[],"validation":[]}')
    lib.register_project(project)
    destination = tmp_path / "destination"
    shutil.copytree(source, destination)
    target = destination / project.name
    (target / "data.json").unlink()
    assert relocation.build(lib, [(source, destination)]).errors
    shutil.copy2(project / "data.json", target / "data.json")
    source.rename(source.with_suffix(".offline"))
    plan = relocation.build(lib, [(source, destination)])
    assert plan.warnings and not plan.errors
    before = lib.read_bytes()
    (target / workspace.project.train_input).write_bytes(b"changed after preview")
    with pytest.raises(ValueError, match="changed since preview"):
        relocation.apply(lib, plan, confirmed=True)
    assert lib.read_bytes() == before


def test_virtual_descriptive_reconciliation(tmp_path, native):
    from tests.paranam.test_virtual_project_migration import completed_without_rendering
    from paranam.virtual_project_migration import validate_project
    from paranam.workspace import Workspace

    source = tmp_path / 'source'
    source.mkdir()
    rig = Workspace(native.directory.rename(source / native.directory.name))
    completed_without_rendering(rig)
    lib = CaptureLibrary(tmp_path / 'central')
    ids = lib.register_project(rig.directory)
    before = lib.read_bytes()
    path = rig.directory / 'capture_project.json'
    raw = json.loads(path.read_bytes())
    raw['user_metadata']['name'] = 'Reviewed fusion'
    path.write_text(json.dumps(raw))
    dst = tmp_path / 'new'
    shutil.copytree(source, dst)
    plan = relocation.build(lib, [(source, dst)])
    assert not plan.errors, plan.errors
    assert len(plan.reconciliations) == 1
    history = relocation.apply(lib, plan, confirmed=True, reconcile_confirmed=True)
    moved = dst / rig.directory.name
    assert validate_project(moved, allow_metadata_edits=True)['captures'] == 1
    assert lib.resolve(ids[0]).is_relative_to(moved)
    relocation.restore(lib, history, confirmed=True)
    assert lib.read_bytes() == before
