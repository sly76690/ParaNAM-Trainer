"""Reviewed, copy-only project imports for the native ParaNAM Workspace.

Unlike the engine prototype, this adapter understands switches, static groups,
volume calibration, capture-level attenuation, native timing QA and tail validation.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

import numpy as np
import soundfile as sf

from nam.capture.project import CaptureProject, WindowModel, atomic_write_json
from nam.capture.params import KnobSpec, SwitchSpec
from nam.capture.planner import _capture_grid_values
from .capture_manager import CaptureManager, key, safe_path, metadata, combination_key


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            result.update(chunk)
    return result.hexdigest()


def inventory(root):
    root = Path(root)
    return {
        p.relative_to(root).as_posix(): digest(safe_path(root, p.relative_to(root)))
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.suffix.lower() in (".json", ".wav")
    }


def wav(path):
    result = hashlib.sha256()
    peak = 0.0
    with sf.SoundFile(path) as stream:
        rate, frames = stream.samplerate, len(stream)
        if stream.channels != 1 or not frames:
            raise ValueError("Capture WAV must be non-empty and mono")
        result.update(f"{rate}:{frames}".encode())
        for block in stream.blocks(blocksize=65536, dtype="float64"):
            if not np.isfinite(block).all():
                raise ValueError("Non-finite WAV samples")
            peak = max(peak, float(np.abs(block).max()))
            result.update(np.asarray(block, dtype="<f8").tobytes())
    return {"hash": result.hexdigest(), "rate": rate, "frames": frames, "peak": peak}


@dataclass
class Source:
    root: Path
    raw: dict
    project: CaptureProject
    preferences: dict
    files: dict
    inputs: dict
    problems: list
    data_rows: dict
    facts: dict


def inspect_source(path, verified=None):
    root = Path(path).resolve()
    files = inventory(root)
    raw_bytes = safe_path(root, "capture_project.json").read_bytes()
    if hashlib.sha256(raw_bytes).hexdigest() != files.get("capture_project.json"):
        raise ValueError("Source changed during inspection")
    raw = json.loads(raw_bytes)
    if raw.get("version") != 1:
        raise ValueError("Unsupported native project schema")
    normalized = copy.deepcopy(raw)
    for entry in normalized.get("entries", []):
        # Engine SLY history remains intact in the archive. Do not manufacture a
        # captured status when adapting an unsupported engine-side state.
        if entry.get("status", "pending") not in ("pending", "captured"):
            entry.setdefault("user_metadata", {})["sly_manager"] = {
                "state": "excluded",
                "import_issues": ["Legacy engine capture state requires review"],
                "original_state": entry["status"],
            }
            entry["status"] = "pending"
    # Missing historical calibration is unknown, never a model default.
    for name in ("input_level_dbu", "output_level_dbu", "capture_level_dbfs"):
        normalized.setdefault(name, None)
    project = CaptureProject.model_validate(normalized)
    project.control_specs()
    facts = copy.deepcopy(raw)
    allowed = {
        "input_level_dbu",
        "output_level_dbu",
        "capture_level_dbfs",
        "alignment_reference",
        "alignment_lead_samples",
        "fixed_settings",
    }
    if verified is not None and not isinstance(verified, dict):
        raise ValueError("Verified metadata must contain named facts")
    for name, value in (verified or {}).items():
        if name not in allowed or value is None:
            raise ValueError("Unknown or unsupported verified metadata")
        previous = (
            raw.get("user_metadata", {}).get(
                "fixed_settings", raw.get("fixed_settings")
            )
            if name == "fixed_settings"
            else raw.get(name)
        )
        if previous is not None and previous != value:
            raise ValueError(f"Verified metadata contradicts recorded {name}")
        facts[name] = value
        if name == "fixed_settings":
            facts.setdefault("user_metadata", {})["fixed_settings"] = value
            project.user_metadata["fixed_settings"] = value
        else:
            setattr(project, name, value)
    project = CaptureProject.model_validate(project.model_dump())

    preferences = (
        json.loads((root / "paranam.json").read_bytes())
        if (root / "paranam.json").is_file()
        else {}
    )
    inputs, problems = {}, []
    for split in ("train", "validation"):
        relative = raw.get(f"{split}_input")
        try:
            if relative is None:
                raise ValueError("Input path unknown")
            inputs[split] = wav(safe_path(root, relative))
            if (
                raw.get("sample_rate") is not None
                and inputs[split]["rate"] != raw["sample_rate"]
            ):
                problems.append("Declared sample rate contradicts input WAV")
        except (OSError, ValueError, RuntimeError) as error:
            problems.append(f"{split} input: {error}")
    if inventory(root) != files:
        raise ValueError("Source changed during inspection")
    data_rows = {}
    if (root / "data.json").is_file():
        dataset = json.loads((root / "data.json").read_bytes())
        for split in ("train", "validation"):
            for row in dataset.get(split) or []:
                data_rows[(split, row.get("y_path"))] = {
                    **dataset.get("common", {}),
                    **row,
                }
    if inventory(root) != files:
        raise ValueError("Source changed during metadata inspection")
    return Source(
        root, raw, project, preferences, files, inputs, problems, data_rows, facts
    )


def alignment(raw):
    from nam.capture.session import (
        MAX_LEGACY_ALIGNMENT_REFERENCE,
        MAX_AUTOMATIC_ALIGNMENT_LEAD_SAMPLES,
    )

    if raw.get("alignment_reference") is not None:
        value = raw["alignment_reference"]
        return (
            ("legacy", value)
            if isinstance(value, (int, float))
            and math.isfinite(value)
            and 0 < value <= MAX_LEGACY_ALIGNMENT_REFERENCE
            else None
        )
    if raw.get("alignment_lead_samples") is not None:
        value = raw["alignment_lead_samples"]
        return (
            ("peak", value)
            if isinstance(value, (int, float))
            and math.isfinite(value)
            and 0 < value <= MAX_AUTOMATIC_ALIGNMENT_LEAD_SAMPLES
            else None
        )
    return None


def context_issues(source, target):
    issues = list(source.problems) + list(target.problems)
    for candidate in (source, target):
        if (
            any(
                candidate.facts.get(name) is not None
                for name in ("alignment_reference", "alignment_lead_samples")
            )
            and alignment(candidate.facts) is None
        ):
            issues.append("Invalid alignment reference")

    def controls(project):
        return sorted(
            (
                (c.name, "switch", tuple(c.enum_names))
                if isinstance(c, SwitchSpec)
                else (c.name, "knob", c.min, c.max, c.clean_volume)
            )
            for c in project.control_specs()
        )

    if controls(source.project) != controls(target.project):
        issues.append("Control definitions differ (including switch neural positions)")
    if source.project.capture_type != target.project.capture_type:
        issues.append("Parametric/static project types differ")
    for split in ("train", "validation"):
        if (
            split not in source.inputs
            or split not in target.inputs
            or source.inputs[split]["hash"] != target.inputs[split]["hash"]
        ):
            issues.append(f"Different or unknown {split} input signal/rate")
    for field in ("input_level_dbu", "output_level_dbu", "capture_level_dbfs"):
        if (
            source.facts.get(field) is not None
            and target.facts.get(field) is not None
            and source.facts[field] != target.facts[field]
        ):
            issues.append(f"Different {field}")
    fixed = lambda src: src.facts.get("user_metadata", {}).get(
        "fixed_settings", src.facts.get("fixed_settings")
    )
    if (
        fixed(source) is not None
        and fixed(target) is not None
        and fixed(source) != fixed(target)
    ):
        issues.append("Fixed rig settings differ")
    if (
        alignment(source.facts) is not None
        and alignment(target.facts) is not None
        and alignment(source.facts) != alignment(target.facts)
    ):
        issues.append("Alignment references differ")
    if source.project.output_gain != target.project.output_gain:
        issues.append("Native output-volume calibration curves differ")
    return list(dict.fromkeys(issues))


def unknown_context(source, target):
    warnings = []
    for field in ("input_level_dbu", "output_level_dbu", "capture_level_dbfs"):
        if source.facts.get(field) is None or target.facts.get(field) is None:
            warnings.append(f"Unknown {field}")
    fixed = lambda src: src.facts.get("user_metadata", {}).get(
        "fixed_settings", src.facts.get("fixed_settings")
    )
    if fixed(source) is None or fixed(target) is None:
        warnings.append("Unknown fixed rig settings")
    if alignment(source.facts) is None or alignment(target.facts) is None:
        warnings.append("Unknown alignment reference")
    return warnings


def documented_review(value):
    return (
        isinstance(value, dict)
        and value.get("hardware_unchanged") is True
        and value.get("alignment_verified") is True
        and isinstance(value.get("note"), str)
        and bool(value["note"].strip())
    )


def timing_verified(entry, info):
    """Require recorded native timing evidence before combining unknown contexts."""
    qa = entry.qa
    return bool(
        info
        and entry.delay is not None
        and abs(entry.delay) < info["frames"]
        and qa
        and qa.impulse_detected is True
        and qa.end_timing_detected is True
        and qa.clock_drift_samples is not None
        and abs(qa.clock_drift_samples) < 0.1 - 1e-9
    )


@dataclass
class Review:
    sources: list
    target: Source
    workspace: object
    rows: list
    snapshot: dict | None
    manual_review: dict | None = None

    def summary(self, selected=None):
        result = {
            name: sum(row["kind"] == name for row in self.rows)
            for name in ("compatible", "duplicate", "excluded", "invalid", "pending")
        }
        result["warnings"] = sum(bool(row["warnings"]) for row in self.rows)
        from .workspace import Workspace

        projected = (
            copy.copy(self.workspace)
            if self.workspace
            else Workspace.__new__(Workspace)
        )
        projected.directory = self.target.root
        projected.project = (
            self.workspace.project if self.workspace else self.target.project
        ).model_copy(deep=True)
        if self.workspace is None:
            projected.project.entries = []
        selected = (
            {
                row["id"]
                for row in self.rows
                if (self.workspace is None and len(self.sources) == 1)
                or (row["kind"] in ("compatible", "pending") and not row["issues"])
            }
            if selected is None
            else set(selected)
        )
        for row in self.rows:
            if row["id"] not in selected or row["kind"] == "duplicate":
                continue
            entry = row["entry"].model_copy(deep=True)
            entry.user_metadata.setdefault("sly_manager", {})["import_issues"] = row[
                "issues"
            ]
            if row["fill"]:
                projected.project.entries = [
                    e for e in projected.project.entries if e.y_path != row["fill"]
                ]
            projected.project.entries.append(entry)
        try:
            result["missing"] = (
                len(CaptureManager(projected).missing())
                if projected.project.capture_type == "parametric"
                else None
            )
        except ValueError:
            result["missing"] = "manual selection (large grid or frozen source)"
        result["selected"] = len(selected)
        return result


def preview(paths, workspace=None, verified=None, manual_review=None):
    verified = verified or {}
    sources = [
        inspect_source(path, verified.get(str(Path(path).resolve()))) for path in paths
    ]
    if not sources:
        raise ValueError("Choose a source project")
    target = (
        inspect_source(
            workspace.directory, verified.get(str(workspace.directory.resolve()))
        )
        if workspace
        else sources[0]
    )
    if (
        workspace
        and CaptureProject.model_validate(target.raw).model_dump()
        != workspace.project.model_dump()
    ):
        raise ValueError(
            "Destination has unsaved or externally changed metadata; reload first"
        )
    seen = (
        {
            combination_key(workspace.project, e.params, e.split): e
            for e in workspace.project.entries
            if e.split in ("train", "validation")
        }
        if workspace
        else {}
    )
    combining = workspace is not None or len(sources) > 1
    if manual_review is not None and not documented_review(manual_review):
        raise ValueError(
            "Manual review requires a note, unchanged hardware and verified alignment"
        )
    rows = []
    for index, source in enumerate(sources):
        common = context_issues(source, target)
        unknown = unknown_context(source, target)
        if combining and unknown:
            for prior in target.project.captured_entries():
                if prior.synthetic_mute or prior.split == "gain":
                    continue
                try:
                    evidence = wav(safe_path(target.root, prior.y_path))
                except (OSError, ValueError, RuntimeError):
                    evidence = None
                if not timing_verified(prior, evidence):
                    common.append(
                        "Destination timing evidence insufficient to verify alignment for merge"
                    )
                    break
        for offset, original in enumerate(source.project.entries):
            entry = original.model_copy(deep=True)
            issues = list(common) + list(metadata(entry).get("import_issues", []))
            warnings = list(unknown)
            if combining and unknown and not documented_review(manual_review):
                issues.append(
                    "Unknown merge conditions require documented manual validation"
                )
            kind, info = "compatible", None
            if entry.split in ("train", "validation") and any(
                getattr(c, "clean_volume", False) and entry.params.get(c.name) != c.max
                for c in source.project.control_specs()
            ):
                issues.append(
                    "Neural capture was not recorded at native Linear Volume maximum"
                )
            row_data = source.data_rows.get((entry.split, entry.y_path), {})
            if (
                row_data.get("params") is not None
                and row_data["params"]
                != {
                    name: value
                    for name, value in entry.params.items()
                    if name
                    not in {
                        c.name
                        for c in source.project.control_specs()
                        if getattr(c, "clean_volume", False)
                    }
                }
                and source.project.capture_type != "static"
            ):
                issues.append("Dataset parameters contradict project metadata")
            if row_data.get("delay") is not None:
                if entry.delay is None:
                    entry.delay = row_data["delay"]
                elif entry.delay != row_data["delay"]:
                    issues.append("Dataset latency contradicts project metadata")
            entry.capture_input = (
                row_data.get("x_path")
                or entry.capture_input
                or source.raw.get(f"{entry.split}_input")
            )
            if all(
                name in row_data for name in ("start_seconds", "stop_seconds", "ny")
            ):
                entry.capture_window = WindowModel.model_validate(row_data)
            elif entry.capture_window is None and f"{entry.split}_window" in source.raw:
                entry.capture_window = source.project.window_for_split(
                    entry.split
                ).model_copy(deep=True)
            elif entry.capture_window is None and entry.split != "gain":
                warnings.append("Unknown capture window")
                if combining:
                    issues.append("Capture window required for merging")
            if entry.split == "gain" and (workspace is not None or index > 0):
                issues.append(
                    "Gain rows are preserved as source assets; use native volume calibration"
                )
            try:
                info = wav(safe_path(source.root, entry.y_path))
                expected = source.inputs.get(entry.split)
                if entry.split != "gain" and (
                    expected is None or info["rate"] != expected["rate"]
                ):
                    issues.append("Capture sample rate differs from its input")
                if entry.split in ("train", "validation") and entry.capture_input:
                    actual_input = wav(safe_path(source.root, entry.capture_input))
                    if expected is None or actual_input["hash"] != expected["hash"]:
                        issues.append(
                            "Per-capture input differs from project reference"
                        )
                    if info["frames"] != actual_input["frames"]:
                        issues.append("Capture length differs from its input")
                if info["peak"] >= 0.999:
                    issues.append("Clipped capture")
                if (
                    info["peak"] < 1e-4
                    and not entry.synthetic_mute
                    and not entry.user_metadata.get("output_gain", {}).get(
                        "silent_minimum"
                    )
                ):
                    issues.append(
                        "Silent recording: confirm using native Mute workflow"
                    )
                if (
                    entry.delay is None
                    and not entry.synthetic_mute
                    and not entry.user_metadata.get("output_gain", {}).get(
                        "silent_minimum"
                    )
                ):
                    warnings.append("Capture delay unknown")
                    if combining:
                        issues.append("Capture alignment required for merging")
                if entry.qa and (
                    entry.qa.end_timing_detected is False
                    or (
                        entry.qa.clock_drift_samples is not None
                        and abs(entry.qa.clock_drift_samples) >= 0.1 - 1e-9
                    )
                ):
                    issues.append("Native timing QA rejected this capture")
                if entry.status == "pending":
                    issues.append(
                        "WAV is not recorded as captured; provenance unresolved"
                    )
            except (OSError, ValueError, RuntimeError) as error:
                if (
                    entry.status == "pending"
                    and not safe_path(source.root, entry.y_path).exists()
                ):
                    kind = "pending"
                else:
                    issues.append(str(error))
                    kind = "invalid"
            if (
                combining
                and unknown
                and entry.status == "captured"
                and not entry.synthetic_mute
            ):
                if not timing_verified(entry, info):
                    issues.append(
                        "Native timing evidence insufficient to verify alignment for merge"
                    )
            if issues and kind == "compatible":
                kind = "excluded"
            fill = None
            rows.append(
                {
                    "id": f"{index}:{offset}",
                    "source": index,
                    "entry": entry,
                    "original": source.raw["entries"][offset],
                    "kind": kind,
                    "issues": list(dict.fromkeys(issues)),
                    "warnings": list(dict.fromkeys(warnings)),
                    "fill": fill,
                    "wav": info,
                }
            )
    # Prefer a usable recording over an earlier incompatible source. Reserve all
    # combinations afterwards so excluded/pending duplicates are visible too.
    for row in sorted(rows, key=lambda row: (row["kind"] != "compatible", row["id"])):
        entry = row["entry"]
        if (
            not combining
            or entry.split == "gain"
            or target.project.capture_type == "static"
        ):
            continue
        signature = combination_key(target.project, entry.params, entry.split)
        prior = seen.get(signature)
        if prior is not None:
            if (
                workspace
                and prior.status == "pending"
                and prior.split == entry.split
                and not CaptureManager(workspace)._recorded(prior)
                and row["kind"] == "compatible"
            ):
                row["fill"] = prior.y_path
            else:
                row["kind"] = "duplicate"
                row["issues"].append(f"Combination already exists in {prior.split}")
        seen[signature] = entry
    return Review(
        sources,
        target,
        workspace,
        rows,
        workspace.project.model_dump() if workspace else None,
        copy.deepcopy(manual_review),
    )


def apply(review, destination, *, selected=None, confirmed=False):
    if not confirmed:
        raise ValueError("Review and confirm the import first")
    destination = Path(destination).resolve()
    for source in review.sources:
        if (
            destination == source.root
            or destination.is_relative_to(source.root)
            or source.root.is_relative_to(destination)
        ):
            raise ValueError("Destination must be separate from every source")
        if inventory(source.root) != source.files:
            raise ValueError("Source changed after preview")
    existing = review.workspace
    if existing:
        if (
            destination != existing.directory
            or inventory(destination) != review.target.files
            or existing.project.model_dump() != review.snapshot
        ):
            raise ValueError("Destination changed after preview")
    elif destination.exists() and any(destination.iterdir()):
        raise ValueError("Choose an empty destination")
    selected = (
        {
            r["id"]
            for r in review.rows
            if (review.workspace is None and len(review.sources) == 1)
            or (r["kind"] in ("compatible", "pending") and not r["issues"])
        }
        if selected is None
        else set(selected)
    )
    if selected - {r["id"] for r in review.rows} or any(
        r["kind"] == "duplicate" and r["id"] in selected for r in review.rows
    ):
        raise ValueError("Unknown or duplicate capture selection")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".paranam-import-", dir=destination.parent
    ) as temp:
        stage = Path(temp)
        batch = uuid4().hex
        for index, source in enumerate(review.sources):
            for relative, fingerprint in source.files.items():
                target = stage / "imports" / batch / str(index) / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(safe_path(source.root, relative), target)
                if digest(target) != fingerprint:
                    raise ValueError("Source changed while copying")
        from .workspace import Workspace, DEFAULTS

        ws = copy.copy(existing) if existing else Workspace.__new__(Workspace)
        ws.directory = destination
        ws.project = (
            existing.project if existing else review.target.project
        ).model_copy(deep=True)
        for name in (
            "input_level_dbu",
            "output_level_dbu",
            "capture_level_dbfs",
            "alignment_reference",
            "alignment_lead_samples",
        ):
            if (
                review.target.raw.get(name) is None
                and review.target.facts.get(name) is not None
            ):
                setattr(ws.project, name, review.target.facts[name])
        if review.target.facts.get("fixed_settings") is not None:
            ws.project.user_metadata["fixed_settings"] = review.target.facts[
                "fixed_settings"
            ]
        ws.preferences = copy.deepcopy(
            existing.preferences
            if existing
            else {**DEFAULTS, **review.target.preferences}
        )
        if not existing:
            ws.project.entries = []
            ws.project.name = destination.name
            mode = review.target.preferences.get("input_mode", "custom")
            train_name = {
                "standard": "input_standard.wav",
                "tts": "input_tts_v11.wav",
                "trunc": "input_trunc.wav",
            }.get(mode, "input_custom.wav")
            for split, filename in (
                ("train", train_name),
                ("validation", "input_validation.wav"),
            ):
                original = review.target.raw.get(f"{split}_input")
                if original is not None:
                    copied_input = safe_path(stage / "imports" / batch / "0", original)
                    if copied_input.is_file():
                        shutil.copy2(copied_input, stage / filename)
                setattr(ws.project, f"{split}_input", filename)
            ws.preferences.update(input_mode=mode, custom_input=train_name)
            ws.preferences.pop("_queue_source_project", None)
            ws.preferences.pop("_retrain_source_job", None)
        ws.preferences["capture_level_dbfs"] = ws.project.capture_level_dbfs
        ws.draft_controls = [c.to_dict() for c in ws.project.control_specs()]
        groups, raw_records, active_paths = {}, [], {}
        for row in review.rows:
            if row["id"] not in selected:
                continue
            source = review.sources[row["source"]]
            entry = row["entry"].model_copy(deep=True)
            archive = f"imports/{batch}/{row['source']}"
            original_path = entry.y_path
            entry.y_path = f"captures/import_{batch}_{row['id'].replace(':', '_')}.wav"
            try:
                copied = safe_path(stage / archive, original_path)
                if copied.is_file():
                    target = stage / entry.y_path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(copied, target)
            except ValueError:
                pass
            entry.capture_input = (
                f"{archive}/{entry.capture_input}" if entry.capture_input else None
            )
            if row["source"] == 0:
                active_paths[original_path] = entry.y_path
            manifest = source.root / "captures_raw" / "manifest.json"
            if manifest.is_file():
                for record in json.loads(manifest.read_bytes()).get("captures", []):
                    if record.get("y_path") != original_path:
                        continue
                    transformed = dict(
                        record, y_path=entry.y_path, x_path=entry.capture_input
                    )
                    for field, suffix in (
                        ("raw", ".wav"),
                        ("raw_loopback", "_lb.wav"),
                        ("playback", "_playback.wav"),
                        ("main_playback", "_main_playback.wav"),
                        ("loopback_playback", "_loopback_playback.wav"),
                    ):
                        name = record.get(field)
                        if not name:
                            continue
                        original_raw = safe_path(
                            stage / archive, f"captures_raw/{name}"
                        )
                        if original_raw.is_file():
                            filename = Path(entry.y_path).stem + suffix
                            target_raw = stage / "captures_raw" / filename
                            target_raw.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(original_raw, target_raw)
                            transformed[field] = filename
                    raw_records.append(transformed)
            entry.user_metadata["sly_manager"] = {
                **metadata(entry),
                "import_issues": row["issues"],
                "import_warnings": row["warnings"],
                "manual_review": review.manual_review,
                "source": str(source.root),
                "original_entry": row["original"],
                "archive": archive,
            }
            if row["issues"]:
                entry.user_metadata["sly_manager"]["state"] = "excluded"
            if ws.project.capture_type == "static" and entry.capture_id:
                entry.capture_id = groups.setdefault(
                    (row["source"], entry.capture_id), uuid4().hex
                )
            if row["fill"]:
                prior = next(e for e in ws.project.entries if e.y_path == row["fill"])
                entry.index = prior.index
                ws.project.entries[ws.project.entries.index(prior)] = entry
            else:
                entry.index = (
                    max(
                        (e.index for e in ws.project.entries if e.split == entry.split),
                        default=-1,
                    )
                    + 1
                )
                ws.project.entries.append(entry)
        if not existing:

            def rebase_reference(value):
                if isinstance(value, str):
                    return active_paths.get(
                        value,
                        (
                            f"imports/{batch}/0/{value}"
                            if value in review.sources[0].files
                            else value
                        ),
                    )
                if isinstance(value, list):
                    return [rebase_reference(item) for item in value]
                if isinstance(value, dict):
                    return {
                        name: rebase_reference(item) for name, item in value.items()
                    }
                return value

            ws.project.output_gain = rebase_reference(ws.project.output_gain)
            ws.project.output_gain_state = rebase_reference(
                ws.project.output_gain_state
            )
        manifest_path = destination / "captures_raw" / "manifest.json"
        before_manifest = (
            manifest_path.read_bytes() if manifest_path.is_file() else None
        )
        merged_manifest = (
            json.loads(before_manifest) if before_manifest else {"captures": []}
        )
        merged_manifest["captures"] = merged_manifest.get("captures", []) + raw_records
        # Add actual acquired positions; do not import unrelated incompatible grids.
        for i, control in enumerate(ws.project.control_specs()):
            if not isinstance(control, KnobSpec):
                continue
            values = _capture_grid_values(control.to_param_spec(), control.step)
            values += [
                e.params[control.name]
                for e in ws.project.entries
                if control.name in e.params
                and isinstance(e.params[control.name], (int, float))
                and control.min <= e.params[control.name] <= control.max
            ]
            config = {**control.to_dict(), "allowed_values": values}
            from nam.capture.project import KnobModel

            ws.project.knobs[i] = KnobModel.from_knob_spec(KnobSpec.from_dict(config))
        ws.draft_controls = [c.to_dict() for c in ws.project.control_specs()]
        ws.preferences["draft_controls"] = ws.draft_controls
        if ws.project.capture_type == "static":
            ws.preferences["static_captures"] = [
                {
                    "id": g[0].capture_id,
                    "name": g[0].capture_name or "Capture",
                    "metadata": g[0].user_metadata,
                }
                for g in ws.static_groups()
            ]
        atomic_write_json(
            stage / "imports" / batch / "review.json",
            {
                "summary": review.summary(selected),
                "selected": sorted(selected),
                "manual_review": review.manual_review,
                "sources": [
                    {
                        "metadata": s.raw,
                        "verified_facts": s.facts,
                        "preferences": s.preferences,
                        "inventory": s.files,
                    }
                    for s in review.sources
                ],
            },
        )
        for source in review.sources:
            if inventory(source.root) != source.files:
                raise ValueError("Source changed during copy")
        if not existing:
            temporary_root = stage / "project"
            temporary_root.mkdir()
            for directory in ("imports", "captures", "captures_raw"):
                if (stage / directory).exists():
                    shutil.move(stage / directory, temporary_root / directory)
            for input_path in stage.glob("*.wav"):
                shutil.move(input_path, temporary_root / input_path.name)
            ws.directory = temporary_root
            atomic_write_json(
                temporary_root / "captures_raw" / "manifest.json", merged_manifest
            )
            CaptureManager(ws)._commit(lambda candidate: None)
            if destination.exists():
                destination.rmdir()
            os.rename(temporary_root, destination)
            ws.directory = destination
            return ws
        if inventory(destination) != review.target.files:
            raise ValueError("Destination changed during copy")
        published = []
        try:
            for folder in ("imports", "captures", "captures_raw"):
                if not (stage / folder).exists():
                    continue
                for src in (stage / folder).rglob("*"):
                    if src.is_file():
                        target = destination / src.relative_to(stage)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with src.open("rb") as original, target.open("xb") as output:
                            published.append(target)
                            shutil.copyfileobj(original, output)

            if before_manifest is not None:
                atomic_write_json(
                    destination / "imports" / batch / "raw_manifest_before.json",
                    json.loads(before_manifest),
                )
            atomic_write_json(manifest_path, merged_manifest)

            def commit(candidate):
                candidate.project, candidate.preferences, candidate.draft_controls = (
                    ws.project,
                    ws.preferences,
                    ws.draft_controls,
                )

            CaptureManager(existing)._commit(commit)
        except BaseException:
            if before_manifest is None:
                manifest_path.unlink(missing_ok=True)
            else:
                manifest_path.write_bytes(before_manifest)
            for target in published:
                target.unlink(missing_ok=True)
            raise
        return existing
