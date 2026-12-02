"""Resumable derived datasets, source copies and auditable serial-model provenance."""

from __future__ import annotations
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
import copy
import json
import os
from pathlib import Path
import shutil
from uuid import uuid4

import numpy as np
import soundfile as sf
from nam.capture.project import CaptureProject, QAModel, WindowModel, atomic_write_json
from .capture_manager import CaptureManager, safe_path
from .playback import runtime_path
from .sly_library import CaptureLibrary, sha256
from .virtual_reamp import Stage, Cancelled, check_cancel, render_file


class DerivedJob:
    def __init__(
        self, source, destination, stages, *, block_size=2048, warmup_seconds=0.25
    ):
        self.source, self.root = Path(source).resolve(), Path(destination).resolve()
        if (
            self.root == self.source
            or self.root.is_relative_to(self.source)
            or self.source.is_relative_to(self.root)
        ):
            raise ValueError(
                "Derived destination must be separate from the original project"
            )
        self.raw = json.loads((self.source / "capture_project.json").read_text())
        normalized = copy.deepcopy(self.raw)
        for name in ("input_level_dbu", "output_level_dbu", "capture_level_dbfs"):
            normalized.setdefault(name, None)
        self.project = CaptureProject.model_validate(normalized)
        self.project.control_specs()
        if self.project.output_gain or any(
            getattr(c, "clean_volume", False) for c in self.project.control_specs()
        ):
            raise ValueError(
                "Analytic Linear Volume cannot be carried through nonlinear models; use a fully captured volume grid"
            )
        self.entries = [
            e.model_copy(deep=True)
            for e in self.project.captured_entries(include_synthetic=True)
            if e.split in ("train", "validation")
        ]
        if not self.entries:
            raise ValueError("Source has no usable training/validation captures")
        self.stages, self.block, self.warmup = list(stages), block_size, warmup_seconds
        if not stages:
            raise ValueError("Select at least one NAM model")
        self.preferences = (
            json.loads((self.source / "paranam.json").read_text())
            if (self.source / "paranam.json").exists()
            else {}
        )
        dataset = (
            json.loads((self.source / "data.json").read_text())
            if (self.source / "data.json").exists()
            else {}
        )
        rows = {
            (split, row["y_path"]): {**dataset.get("common", {}), **row}
            for split in ("train", "validation")
            for row in dataset.get(split) or []
        }
        files = {"capture_project.json"}
        files.update(
            name
            for name in ("paranam.json", "data.json")
            if (self.source / name).is_file()
        )
        for entry in self.entries:
            row = rows.get((entry.split, entry.y_path), {})
            if row.get("params") is not None and row["params"] != entry.params:
                raise ValueError(
                    "Source dataset parameters contradict capture metadata"
                )
            if row.get("delay") is not None:
                if entry.delay is not None and entry.delay != row["delay"]:
                    raise ValueError("Contradictory source delay metadata")
                entry.delay = row["delay"]
            entry.capture_input = (
                row.get("x_path")
                or entry.capture_input
                or self.project.input_for_split(entry.split)
            )
            if all(k in row for k in ("start_seconds", "stop_seconds", "ny")):
                entry.capture_window = WindowModel.model_validate(row)
            if not entry.synthetic_mute:
                files.add(entry.y_path)
            files.add(entry.capture_input)
        for split in ("train", "validation"):
            files.add(self.project.input_for_split(split))
        self.hashes = {
            name: sha256(safe_path(self.source, name)) for name in sorted(files)
        }
        self.config = dict(
            version=1,
            source=str(self.source),
            source_files=self.hashes,
            stages=[stage.receipt() for stage in self.stages],
            block_size=block_size,
            warmup_seconds=warmup_seconds,
            native_runtime_sha256=sha256(runtime_path()),
            normalization="none",
            output_subtype="FLOAT",
        )
        self.path = self.root / "virtual-reamp-job.json"
        if self.root.exists() and any(self.root.iterdir()):
            if not self.path.is_file():
                raise ValueError("Destination is not an empty or resumable derived job")
            self.state = json.loads(self.path.read_text())
            if self.state.get("config") != self.config:
                raise ValueError(
                    "Source, model or settings changed; use a new destination"
                )
        else:
            self.root.mkdir(parents=True, exist_ok=True)
            with self.lock():
                if self.path.exists():
                    raise ValueError("Another job reserved this destination; reload it")
                self.state = dict(config=self.config, status="pending", completed={})
                self.save()

    @contextmanager
    def lock(self):
        lock = self.root / ".virtual-reamp.lock"
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            yield
        finally:
            lock.unlink()

    def save(self):
        atomic_write_json(self.path, self.state)

    def verify_sources(self):
        if any(
            sha256(safe_path(self.source, name)) != value
            for name, value in self.hashes.items()
        ):
            raise ValueError(
                "Source files changed; original alignment/provenance cannot be certified"
            )
        if any(
            stage.receipt() != receipt
            for stage, receipt in zip(self.stages, self.config["stages"])
        ):
            raise ValueError("NAM model changed; use a new destination")
        if sha256(runtime_path()) != self.config["native_runtime_sha256"]:
            raise ValueError("Native runtime changed since this job started")

    def _completed(self):
        for value in self.state["completed"].values():
            target = safe_path(self.root, value["output"])
            if not target.exists() and value.get("temporary"):
                temporary = safe_path(self.root, value["temporary"])
                if (
                    not temporary.is_file()
                    or sha256(temporary) != value["receipt"]["output_sha256"]
                ):
                    raise ValueError(
                        "Incomplete output failed recovery integrity check"
                    )
                os.rename(temporary, target)
            if (
                not target.is_file()
                or sha256(target) != value["receipt"]["output_sha256"]
            ):
                raise ValueError("Completed derived output failed SHA-256 verification")

    def _copy_input(self, relative, target_relative):
        source, target = safe_path(self.source, relative), safe_path(
            self.root, target_relative
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with source.open("rb") as incoming, target.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
        if sha256(target) != self.hashes[relative]:
            raise ValueError("Copied input failed integrity verification")

    def generate(self, *, cancel=None, progress=None):
        with self.lock():
            self.verify_sources()
            self._completed()
            if self.state["status"] == "complete":
                if any(
                    sha256(self.root / name) != value
                    for name, value in self.state["project_files"].items()
                ):
                    raise ValueError("Derived project was edited; refusing overwrite")
                return self.summary()
            self.state["status"] = "running"
            self.save()
            try:
                for index, entry in enumerate(self.entries):
                    check_cancel(cancel)
                    identity = str(index)
                    if identity in self.state["completed"]:
                        if progress:
                            progress((index + 1) / len(self.entries), entry.y_path)
                        continue
                    if entry.synthetic_mute:
                        # Synthetic silence remains an intentional native target, not a fabricated reamp take.
                        continue
                    source = safe_path(self.source, entry.y_path)
                    inp = safe_path(self.source, entry.capture_input)
                    info, reference = sf.info(source), sf.info(inp)
                    if (
                        self.project.sample_rate is not None
                        and info.samplerate != self.project.sample_rate
                    ):
                        raise ValueError("Declared source sample rate contradicts WAV")
                    if (
                        info.channels != 1
                        or reference.channels != 1
                        or info.frames != reference.frames
                        or info.samplerate != reference.samplerate
                    ):
                        raise ValueError(
                            "Source/input lengths, channels or sample rates differ"
                        )
                    if entry.delay is not None and abs(entry.delay) >= info.frames:
                        raise ValueError(
                            "Source alignment delay exceeds the recording length"
                        )
                    if entry.qa and (
                        entry.qa.end_timing_detected is False
                        or entry.qa.clipping
                        or (
                            entry.qa.clock_drift_samples is not None
                            and abs(entry.qa.clock_drift_samples) >= 0.1 - 1e-9
                        )
                    ):
                        raise ValueError(
                            "Source capture has invalid timing or clipping QA"
                        )
                    output = f"captures/virtual_{index:05d}.wav"
                    target = safe_path(self.root, output)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if target.exists():
                        raise ValueError("Untracked output exists; refusing overwrite")
                    temporary = f"captures/.virtual-{uuid4().hex}.wav"
                    receipt = render_file(
                        source,
                        safe_path(self.root, temporary),
                        self.stages,
                        block_size=self.block,
                        warmup_seconds=self.warmup,
                        cancel=cancel,
                        progress=(
                            (
                                lambda p: progress(
                                    (index + p) / len(self.entries), entry.y_path
                                )
                            )
                            if progress
                            else None
                        ),
                    )
                    receipt["source_entry"] = entry.model_dump(mode="json")
                    self.state["completed"][identity] = dict(
                        output=output, temporary=temporary, receipt=receipt
                    )
                    self.save()  # Recoverable checkpoint before publication.
                    os.rename(safe_path(self.root, temporary), target)
                self.verify_sources()
                self.state["status"] = "rendered"
                self.save()
                if progress:
                    progress(1.0, "Virtual captures complete")
            except Cancelled:
                self.state["status"] = "cancelled"
                self.save()
                raise
            except BaseException:
                self.state["status"] = "error"
                self.save()
                raise
        return self.summary()

    def summary(self):
        return dict(
            status=self.state["status"],
            completed=len(self.state["completed"]),
            total=sum(not e.synthetic_mute for e in self.entries),
            clipped=sum(
                v["receipt"]["levels"][-1]["after"]["clipped_samples"] > 0
                for v in self.state["completed"].values()
            ),
            destination=str(self.root),
        )

    def create_project(self, library_root=None, *, register=False):
        with self.lock():
            self.verify_sources()
            self._completed()
            if self.state["status"] == "complete":
                if any(
                    sha256(self.root / name) != value
                    for name, value in self.state["project_files"].items()
                ):
                    raise ValueError("Derived project was edited; refusing overwrite")
                if register or library_root is not None:
                    CaptureLibrary(library_root).register_project(self.root)
                return self.root
            if self.state["status"] != "rendered":
                raise ValueError(
                    "Finish or resume generation before creating the derived project"
                )
            if (self.root / "capture_project.json").exists():
                raise ValueError("A project already exists; refusing overwrite")
            from .workspace import Workspace, DEFAULTS

            ws = Workspace.__new__(Workspace)
            ws.directory = self.root
            ws.project = self.project.model_copy(deep=True)
            ws.project.name = self.root.name
            # Raw digital gains are not a measurement of a physical output converter.
            ws.project.output_level_dbu = None
            ws.project.entries = []
            ws.project.unused_recordings = {}
            ws.preferences = {
                **copy.deepcopy(DEFAULTS),
                **copy.deepcopy(self.preferences),
            }
            ws.preferences.pop("_queue_source_project", None)
            ws.preferences.pop("_retrain_source_job", None)
            ws.preferences.pop("pending_calibration", None)
            if "capture_calibration" in ws.preferences:
                ws.preferences["capture_calibration"]["output_level_dbu"] = None
            ws.preferences["capture_level_dbfs"] = ws.project.capture_level_dbfs
            for split in ("train", "validation"):
                original = self.project.input_for_split(split)
                filename = (
                    "input_validation.wav"
                    if split == "validation"
                    else {
                        "standard": "input_standard.wav",
                        "tts": "input_tts_v11.wav",
                        "trunc": "input_trunc.wav",
                    }.get(ws.preferences.get("input_mode"), "input_custom.wav")
                )
                self._copy_input(original, filename)
                setattr(ws.project, f"{split}_input", filename)
            if ws.preferences.get("input_mode") not in ("standard", "tts", "trunc"):
                ws.preferences.update(
                    input_mode="custom", custom_input=ws.project.train_input
                )
            for index, original in enumerate(self.entries):
                entry = original.model_copy(deep=True)
                provenance = dict(
                    source_project=str(self.source),
                    source_entry=original.model_dump(mode="json"),
                    processing=self.config,
                    alignment="source delay retained; explicit transport latency compensated; musical phase retained",
                )
                if not entry.synthetic_mute:
                    complete = self.state["completed"][str(index)]
                    entry.y_path = complete["output"]
                    receipt = complete["receipt"]
                    provenance["render"] = receipt
                    peak = receipt["levels"][-1]["after"]
                    entry.qa = QAModel(
                        peak=peak["peak_dbfs"], clipping=peak["clipped_samples"] > 0
                    )
                    entry.captured_at = datetime.now(timezone.utc).isoformat()
                    issues = []
                    if peak["clipped_samples"]:
                        issues.append(
                            "Derived output clips; reduce explicit gains and regenerate"
                        )
                    if (
                        entry.capture_window is None
                        and f"{entry.split}_window" not in self.raw
                    ):
                        issues.append(
                            "Source capture window is unknown; verify before training"
                        )
                    if entry.delay is None:
                        issues.append(
                            "Source alignment delay is unknown; verify before training"
                        )
                    if issues:
                        entry.user_metadata["sly_manager"] = {
                            "state": "excluded",
                            "import_issues": issues,
                        }
                relative = f"inputs/{self.hashes[entry.capture_input]}.wav"
                self._copy_input(entry.capture_input, relative)
                entry.capture_input = relative
                entry.user_metadata["virtual_reamp"] = provenance
                ws.project.entries.append(entry)
            ws.project.user_metadata["virtual_reamp"] = self.config
            ws.draft_controls = [c.to_dict() for c in ws.project.control_specs()]
            # Archive models as exact bytes; original paths/hashes remain in provenance.
            for stage, receipt in zip(self.stages, self.config["stages"]):
                target = (
                    self.root
                    / "virtual_models"
                    / (receipt["sha256"] + Path(stage.model).suffix)
                )
                target.parent.mkdir(exist_ok=True)
                if not target.exists():
                    with Path(stage.model).open("rb") as src, target.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                if sha256(target) != receipt["sha256"]:
                    raise ValueError("Archived model changed")
            for name in ("capture_project.json", "paranam.json", "data.json"):
                if name in self.hashes:
                    self._copy_input(name, "virtual_sources/" + name)
            self.verify_sources()
            CaptureManager(ws)._commit(lambda candidate: None)
            self.state["status"] = "complete"
            self.state["project_files"] = {
                name: sha256(self.root / name)
                for name in ("capture_project.json", "paranam.json", "data.json")
            }
            self.save()
            if register or library_root is not None:
                CaptureLibrary(library_root).register_project(self.root)
        return self.root
