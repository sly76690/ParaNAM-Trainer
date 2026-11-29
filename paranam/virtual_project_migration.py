"""Copy and verify a completed Virtual Reamp project. Never renders audio."""

from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import tempfile
from collections import Counter
import soundfile as sf
from nam.capture.project import CaptureProject
from nam.capture.export import build_data_config
from .capture_manager import safe_path
from .sly_library import sha256


def inventory(root):
    root = Path(root).resolve()
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Symlinks require explicit review before migration")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = sha256(path)
    return result


def owned_path(root, value):
    root = Path(root).resolve()
    path = Path(value)
    if path.is_absolute():
        if not path.resolve().is_relative_to(root):
            raise ValueError("Active project reference points outside the project")
        return path.resolve()
    return safe_path(root, path)


def validate_project(
    root, *, expected_count=None, reference_root=None, allow_metadata_edits=False
):
    root = Path(root).resolve()
    reference_root = Path(reference_root).resolve() if reference_root else root

    def resolve(value):
        relative = owned_path(reference_root, value).relative_to(reference_root)
        return safe_path(root, relative)

    job = json.loads((root / "virtual-reamp-job.json").read_text())
    if job.get("status") != "complete":
        raise ValueError("Only a completed derived project can be migrated")
    project = CaptureProject.model_validate_json(
        (root / "capture_project.json").read_text()
    )
    if expected_count is not None and len(project.entries) != expected_count:
        raise ValueError("Unexpected capture count")
    metadata_edits = []
    for name, fingerprint in job["project_files"].items():
        if sha256(safe_path(root, name)) != fingerprint:
            if not allow_metadata_edits:
                raise ValueError(
                    "Project metadata differs from its completed checkpoint; review first"
                )
            metadata_edits.append(name)
    ledger = {resolve(value["output"]): value for value in job["completed"].values()}
    verified = []
    for entry in project.entries:
        if entry.synthetic_mute:
            continue
        audio = resolve(entry.y_path)
        record = ledger.get(audio)
        if record is None or sha256(audio) != record["receipt"]["output_sha256"]:
            raise ValueError("Derived WAV integrity does not match its render receipt")
        receipt = record["receipt"]
        original = receipt["source_entry"]
        if (
            entry.params != original["params"]
            or entry.split != original["split"]
            or entry.delay != original["delay"]
        ):
            raise ValueError(
                "Capture parameters, split or delay differ from the original receipt"
            )
        if entry.status != "captured":
            raise ValueError("Derived acquisition status changed")
        input_path = resolve(
            entry.capture_input or project.input_for_split(entry.split)
        )
        original_input = original.get("capture_input")
        expected_input = job["config"]["source_files"].get(original_input)
        if expected_input is None or sha256(input_path) != expected_input:
            raise ValueError("Original input WAV integrity check failed")
        audio_info, input_info = sf.info(audio), sf.info(input_path)
        if (
            audio_info.frames != receipt["frames"]
            or audio_info.frames != input_info.frames
            or audio_info.samplerate != receipt["sample_rate"]
            or audio_info.samplerate != input_info.samplerate
            or audio_info.channels != 1
            or audio_info.subtype != "FLOAT"
        ):
            raise ValueError("Derived WAV format, length or sample rate changed")
        verified.append(
            dict(
                path=str(audio.relative_to(root)),
                sha256=receipt["output_sha256"],
                frames=audio_info.frames,
                sample_rate=audio_info.samplerate,
                split=entry.split,
                params=entry.params,
                delay=entry.delay,
            )
        )
    for stage in job["config"]["stages"]:
        archive = (
            root / "virtual_models" / (stage["sha256"] + Path(stage["model"]).suffix)
        )
        if not archive.is_file() or sha256(archive) != stage["sha256"]:
            raise ValueError("Archived NAM model integrity check failed")
    data = json.loads((root / "data.json").read_text())
    if data != build_data_config(project):
        raise ValueError(
            "Training dataset references or metadata differ from the project"
        )
    for split in ("train", "validation"):
        for row in data.get(split) or []:
            for key in ("x_path", "y_path"):
                if not resolve(row[key]).is_file():
                    raise ValueError("Missing active dataset WAV reference")
    return dict(
        captures=len(project.entries),
        usable=len(project.captured_entries(include_synthetic=True)),
        splits=dict(Counter(entry.split for entry in project.entries)),
        verified_wavs=verified,
        status="complete",
        metadata_checkpoint_verified=not metadata_edits,
        metadata_edits=metadata_edits,
    )


def migrate_project(source, destination, *, expected_count=None):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if (
        source == destination
        or source.is_relative_to(destination)
        or destination.is_relative_to(source)
    ):
        raise ValueError("Destination must be separate from the retained original")
    if destination.exists():
        raise ValueError("Destination exists; no project will be overwritten")
    if (source / "training").exists():
        raise ValueError(
            "Frozen training instances require their native relocation workflow"
        )
    before = inventory(source)
    source_validation = validate_project(source, expected_count=expected_count)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rewritten = []

    def rebase(value):
        if isinstance(value, str) and (
            value == str(source) or value.startswith(str(source) + os.sep)
        ):
            return str(destination) + value[len(str(source)) :]
        if isinstance(value, list):
            return [rebase(v) for v in value]
        if isinstance(value, dict):
            return {rebase(k): rebase(v) for k, v in value.items()}
        return value

    with tempfile.TemporaryDirectory(
        prefix=".virtual-migration-", dir=destination.parent
    ) as temp:
        staged = Path(temp) / "project"
        shutil.copytree(source, staged)
        if inventory(staged) != before:
            raise ValueError("Copy did not preserve all original files")
        for path in staged.iterdir():
            if not path.is_file() or not path.name.endswith((".json", ".json.bak")):
                continue
            if path.name == "virtual-reamp-job.json":
                continue
            raw = json.loads(path.read_text())
            changed = rebase(raw)
            if changed != raw:
                path.write_text(
                    json.dumps(changed, indent=2, ensure_ascii=False) + "\n"
                )
                rewritten.append(path.name)
        checkpoint = staged / "virtual-reamp-job.json"
        job = json.loads(checkpoint.read_text())
        changed = rebase(job)
        for name in changed["project_files"]:
            changed["project_files"][name] = sha256(safe_path(staged, name))
        if changed != job:
            checkpoint.write_text(
                json.dumps(changed, indent=2, ensure_ascii=False) + "\n"
            )
            rewritten.append(checkpoint.name)
        validate_project(
            staged, expected_count=expected_count, reference_root=destination
        )
        # Verify copied WAVs before publication independently of JSON rebasing.
        after = inventory(staged)
        for name, fingerprint in before.items():
            if name.lower().endswith(".wav") and after[name] != fingerprint:
                raise ValueError("Migration changed an audio file")
        if inventory(source) != before:
            raise ValueError("Original project changed during migration")
        if destination.exists():
            raise ValueError("Destination appeared during copy; refusing overwrite")
        os.rename(staged, destination)
    # A failed final validation leaves the independent copy for inspection, and
    # never removes or edits the retained original.
    final = validate_project(destination, expected_count=expected_count)
    if final != source_validation:
        raise ValueError("Migration changed capture semantics")
    original_unchanged = inventory(source) == before
    if not original_unchanged:
        raise ValueError("Original changed during final validation")
    result = dict(
        source=str(source),
        destination=str(destination),
        original_retained=True,
        original_files_unchanged=True,
        rewritten_json=rewritten,
        copied_files=len(before),
        source_files_sha256=before,
        validation=final,
    )
    (destination / "migration-verification.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
    return result
