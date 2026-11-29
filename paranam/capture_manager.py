"""SLY capture operations adapted to ParaNAM Workspace and its native classifications.

No audio/worker initialization. Native project backup/recovery, synthetic Mute,
static groups, gain calibration and frozen queue snapshots remain authoritative.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from nam.capture.params import KnobSpec, SwitchSpec
from nam.capture.planner import _capture_grid_values
from nam.capture.plan_rules import allows
from nam.capture.project import CaptureEntryModel, KnobModel, atomic_write_json
from nam.capture.export import update_data_json


def metadata(entry):
    return entry.user_metadata.get("sly_manager", {})


def capture_state(entry):
    return metadata(entry).get("state") or (
        "mute"
        if entry.synthetic_mute
        else (
            "error"
            if entry.status == "pending"
            and entry.qa
            and getattr(entry.qa, "end_timing_detected", None) is False
            else entry.status
        )
    )


def key(params):
    return tuple(
        sorted(
            (name, round(float(value), 6) if isinstance(value, (int, float)) else value)
            for name, value in params.items()
        )
    )


def combination_key(project, params, split):
    # Native switch-only models intentionally validate the same positions with
    # a distinct input WAV. Continuous models retain held-out combinations.
    discrete_only = not any(
        isinstance(c, KnobSpec) and not c.clean_volume for c in project.control_specs()
    )
    return (split, key(params)) if discrete_only else key(params)


def safe_path(root, relative):
    path = Path(relative)
    resolved = (Path(root) / path).resolve()
    if (
        path.is_absolute()
        or ".." in path.parts
        or not resolved.is_relative_to(Path(root).resolve())
    ):
        raise ValueError("Path must remain inside the project")
    return resolved


class CaptureManager:
    def __init__(self, workspace):
        self.workspace = workspace
        self.root = workspace.directory
        if (self.root.parent / "spec.json").is_file():
            raise ValueError(
                "Frozen queue instances cannot be edited; use native Retrain"
            )

    def _path(self, entry):
        return safe_path(self.root, entry.y_path)

    def _recorded(self, entry):
        from nam.capture.session import raw_paths

        return (
            entry.status == "captured"
            or entry.captured_at is not None
            or self._path(entry).exists()
            or any(p.exists() for p in raw_paths(self.root, entry.y_path))
        )

    def _new_path(self, split):
        return f"captures/sly_{split}_{uuid4().hex}.wav"

    def _params(self, project, values):
        controls = project.control_specs()
        if set(values) != {c.name for c in controls}:
            raise ValueError("Specify every committed control, including switches")
        params = {}
        for control in controls:
            value = values[control.name]
            if isinstance(control, SwitchSpec):
                if value not in control.enum_names:
                    raise ValueError(f"Unknown position for {control.name}")
                params[control.name] = value
            else:
                value = float(value)
                if control.clean_volume and value != control.max:
                    raise ValueError(
                        "Linear volume must stay at maximum for neural captures; use native calibration for other positions"
                    )
                axis = _capture_grid_values(control.to_param_spec(), control.step)
                nearest = min(axis, key=lambda v: abs(v - value))
                if not math.isfinite(value) or not math.isclose(
                    nearest, value, rel_tol=0, abs_tol=1e-6
                ):
                    raise ValueError(
                        f"{control.name}: value is outside the allowed capture grid"
                    )
                params[control.name] = nearest
        if not allows(project.plan_rules, params):
            raise ValueError("The setting violates a native Avoid rule")
        return params

    def _unique(self, project, params, ignore=None, split="train"):
        if any(
            e is not ignore
            and e.split in ("train", "validation")
            and combination_key(project, e.params, e.split)
            == combination_key(project, params, split)
            for e in project.entries
        ):
            raise ValueError(
                "Duplicate combination (train/validation are held out from each other)"
            )

    def _commit(self, mutate):
        ws = self.workspace
        from .recovery import require_resolved

        for name in ("capture_project.json", "paranam.json"):
            require_resolved(self.root / name)
        candidate = copy.copy(ws)
        candidate.project = ws.project.model_copy(deep=True)
        candidate.preferences = copy.deepcopy(ws.preferences)
        candidate.draft_controls = copy.deepcopy(ws.draft_controls)
        result = mutate(candidate)
        if candidate.project.capture_type == "static":
            ids = {e.capture_id for e in candidate.project.entries}
            candidate.preferences["static_captures"] = [
                group
                for group in candidate.preferences.get("static_captures", [])
                if group["id"] in ids
            ]
            candidate.project.n_train_lhs = len(candidate.static_groups())
        if candidate.project.capture_type == "parametric":
            candidate.preferences["n_validation"] = sum(
                e.split == "validation"
                and candidate.project.classification_for_entry(e) != "avoid"
                for e in candidate.project.entries
            )

        # Work only on editable root configs. Never touch training/ or the queue.
        names = {"capture_project.json", "paranam.json", "data.json"}
        names.update(p.name for p in self.root.glob("model*.json"))
        previous = {
            name: (
                (self.root / name).read_bytes()
                if (self.root / name).is_file()
                else None
            )
            for name in names
        }
        history = self.root / "history" / ("sly-" + uuid4().hex)
        history.mkdir(parents=True)
        for name, payload in previous.items():
            if payload is not None:
                (history / name).write_bytes(payload)
        try:
            candidate.save()
            update_data_json(candidate.project, self.root)
            candidate._sync_control_configs()
        except BaseException:
            for name, payload in previous.items():
                target = self.root / name
                if payload is None:
                    target.unlink(missing_ok=True)
                else:
                    fd, temporary = tempfile.mkstemp(dir=self.root)
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(payload)
                    os.replace(temporary, target)
            raise
        ws.project, ws.preferences, ws.draft_controls = (
            candidate.project,
            candidate.preferences,
            candidate.draft_controls,
        )
        return result

    @staticmethod
    def _entries(project, paths):
        paths = list(dict.fromkeys(paths))
        if not paths:
            raise ValueError("Select one or more captures")
        entries = [e for path in paths for e in project.entries if e.y_path == path]
        if len(entries) != len(paths):
            raise ValueError("Unknown capture selection")
        if project.capture_type == "static":
            groups = {e.capture_id for e in entries if e.capture_id}
            entries = [
                e
                for e in project.entries
                if e.y_path in paths or e.capture_id in groups
            ]
        if any(e.split == "gain" for e in entries):
            raise ValueError("Use native volume calibration for Gain rows")
        return entries

    def add(self, captures):
        captures = list(captures)
        if not captures or self.workspace.project.capture_type != "parametric":
            raise ValueError(
                "Use the native Static capture controls for static projects"
            )

        def mutate(ws):
            added = []
            for split, values in captures:
                if split not in ("train", "validation"):
                    raise ValueError("Choose train or validation")
                params = self._params(ws.project, values)
                self._unique(ws.project, params, split=split)
                entry = CaptureEntryModel(
                    index=max(
                        (e.index for e in ws.project.entries if e.split == split),
                        default=-1,
                    )
                    + 1,
                    split=split,
                    params=params,
                    y_path=self._new_path(split),
                )
                ws.project.entries.append(entry)
                added.append(entry)
            ws.preferences["n_validation"] = sum(
                e.split == "validation"
                and ws.project.classification_for_entry(e) != "avoid"
                for e in ws.project.entries
            )
            return added

        return self._commit(mutate)

    def edit(self, path, values):
        def mutate(ws):
            entry = self._entries(ws.project, [path])[0]
            if self._recorded(entry):
                raise ValueError(
                    "Recorded parameters are immutable; queue a new Recapture first"
                )
            params = self._params(ws.project, values)
            self._unique(ws.project, params, entry, split=entry.split)
            entry.params = params

        self._commit(mutate)

    def set_state(self, paths, state):
        if state not in ("excluded", "skipped", "error", "included"):
            raise ValueError("Use native explicit Mute confirmation for synthetic Mute")

        def mutate(ws):
            for entry in self._entries(ws.project, paths):
                info = entry.user_metadata.setdefault("sly_manager", {})
                if state == "included":
                    if info.get("import_issues"):
                        raise ValueError(
                            "Unresolved import compatibility; use a new acquisition"
                        )
                    info.pop("state", None)
                else:
                    info["state"] = state

        self._commit(mutate)

    def recapture(self, paths, *, confirmed=False):
        if not confirmed:
            raise ValueError("Recapture requires explicit confirmation")

        def mutate(ws):
            entries = self._entries(ws.project, paths)
            for entry in entries:
                original = entry.model_dump(mode="json")
                ws.project.unused_recordings[entry.y_path] = {
                    "entry": original,
                    "context": None,
                }
                entry.y_path = self._new_path(entry.split)
                entry.status = "pending"
                entry.delay = entry.captured_at = entry.qa = entry.stream_config = None
                entry.synthetic_mute = False
                entry.validation_from_tail = False
                entry.capture_input = entry.capture_window = None
                entry.user_metadata["sly_manager"] = {"previous_take": original}
                ws.project.clear_capture_classification(entry)
            return entries

        return self._commit(mutate)

    def delete(self, paths, *, confirmed=False):
        if not confirmed:
            raise ValueError(
                "Delete requires explicit confirmation; audio will be kept"
            )

        def mutate(ws):
            for entry in self._entries(ws.project, paths):
                ws.project.unused_recordings[entry.y_path] = {
                    "entry": entry.model_dump(mode="json"),
                    "context": None,
                }
                ws.project.entries.remove(entry)

        self._commit(mutate)

    def extend_grid(self, name, values, *, replace=False):
        def mutate(ws):
            for i, control in enumerate(ws.project.control_specs()):
                if control.name != name:
                    continue
                if not isinstance(control, KnobSpec):
                    raise ValueError("Switch positions use the native switch editor")
                config = control.to_dict()
                allowed = list(values)
                if not allowed:
                    raise ValueError("Specify at least one allowed value")
                if not replace:
                    allowed += _capture_grid_values(
                        control.to_param_spec(), control.step
                    )
                allowed += [
                    e.params[name] for e in ws.project.entries if name in e.params
                ]
                config["allowed_values"] = allowed
                ws.project.knobs[i] = KnobModel.from_knob_spec(
                    KnobSpec.from_dict(config)
                )
                ws.draft_controls = [c.to_dict() for c in ws.project.control_specs()]
                return
            raise ValueError("Unknown knob")

        self._commit(mutate)

    def missing(self, *, split="train", limit=100000):
        if (
            split not in ("train", "validation")
            or self.workspace.project.capture_type != "parametric"
        ):
            raise ValueError("Missing-grid planning is for parametric projects")
        project = self.workspace.project
        controls = project.control_specs()
        axes = [
            (
                list(c.enum_names)
                if isinstance(c, SwitchSpec)
                else [c.max]
                if c.clean_volume
                else _capture_grid_values(c.to_param_spec(), c.step)
            )
            for c in controls
        ]
        if math.prod(map(len, axes)) > limit:
            raise ValueError(
                "Grid exceeds 100000 combinations; use manual capture selection"
            )
        existing = {
            combination_key(project, e.params, e.split): e
            for e in project.entries
            if e.split in ("train", "validation")
        }
        usable = {
            combination_key(project, e.params, e.split)
            for e in project.captured_entries(include_synthetic=True)
            if e.split in ("train", "validation")
        }
        rows = []
        for values in itertools.product(*axes):
            params = dict(zip((c.name for c in controls), values))
            if combination_key(project, params, split) in usable or not allows(
                project.plan_rules, params
            ):
                continue
            prior = existing.get(combination_key(project, params, split))
            rows.append(
                {
                    "params": params,
                    "split": prior.split if prior else split,
                    "action": (
                        "pending"
                        if prior
                        and prior.status == "pending"
                        and capture_state(prior) == "pending"
                        else "recapture" if prior else "new"
                    ),
                    "path": prior.y_path if prior else None,
                }
            )
        return rows

    def generate_missing(self, params, *, split="train", confirmed=False):
        if not confirmed:
            raise ValueError("Confirm the selected missing captures")
        available = {key(row["params"]): row for row in self.missing(split=split)}
        params = list(params)
        if len({key(p) for p in params}) != len(params) or any(
            key(p) not in available for p in params
        ):
            raise ValueError("Duplicate or already captured selection")

        def mutate(ws):
            paths = []
            for params_row in params:
                row = available[key(params_row)]
                if row["action"] == "pending":
                    paths.append(row["path"])
                    continue
                if row["path"]:
                    entry = self._entries(ws.project, [row["path"]])[0]
                    original = entry.model_dump(mode="json")
                    ws.project.unused_recordings[entry.y_path] = {
                        "entry": original,
                        "context": None,
                    }
                    entry.y_path = self._new_path(entry.split)
                    entry.status = "pending"
                    entry.delay = entry.qa = entry.captured_at = entry.stream_config = (
                        None
                    )
                    entry.synthetic_mute = entry.validation_from_tail = False
                    entry.capture_input = entry.capture_window = None
                    entry.user_metadata["sly_manager"] = {"previous_take": original}
                else:
                    entry = CaptureEntryModel(
                        index=max(
                            (e.index for e in ws.project.entries if e.split == split),
                            default=-1,
                        )
                        + 1,
                        split=split,
                        params=params_row,
                        y_path=self._new_path(split),
                    )
                    ws.project.entries.append(entry)
                paths.append(entry.y_path)
            return paths

        return self._commit(mutate)
