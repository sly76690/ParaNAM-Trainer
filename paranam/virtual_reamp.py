"""Offline native NAM DSP. No device routes, calibration guesses or normalization."""

from __future__ import annotations
from dataclasses import asdict, dataclass, field
from pathlib import Path
import math
import numpy as np
import soundfile as sf
from .playback import NativeModel
from .sly_library import sha256


class Cancelled(RuntimeError):
    pass


def check_cancel(cancel):
    if cancel is not None and cancel():
        raise Cancelled("Virtual reamp cancelled; completed files can be resumed")


@dataclass(frozen=True)
class Stage:
    model: str
    size: str = "full"
    input_db: float = 0.0
    output_db: float = 0.0
    parameters: dict = field(default_factory=dict)
    latency_samples: int = 0

    def __post_init__(self):
        if self.size not in ("full", "lite"):
            raise ValueError("Select Full or Lite")
        if any(
            not math.isfinite(v) or abs(v) > 120
            for v in (self.input_db, self.output_db)
        ):
            raise ValueError("Gains must be finite and within ±120 dB")
        if (
            type(self.latency_samples) is not int
            or not 0 <= self.latency_samples <= 480000
        ):
            raise ValueError(
                "Explicit transport latency must be an integer from 0 to 480000"
            )

    def receipt(self):
        result = asdict(self)
        result["model"] = str(Path(self.model).resolve())
        result["sha256"] = sha256(self.model)
        return result


def levels(samples):
    samples = np.asarray(samples, dtype=np.float64)
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError("Audio must contain finite samples")
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(samples * samples)))
    return dict(
        peak=peak,
        rms=rms,
        peak_dbfs=20 * math.log10(max(peak, 1e-15)),
        rms_dbfs=20 * math.log10(max(rms, 1e-15)),
        clipped_samples=int(np.sum(np.abs(samples) >= 1)),
    )


class OfflineChain:
    """One fresh chain per file; block state is retained inside each native model.

    Native causal DSP has no device/buffer transport delay at matching sample rate.
    Musical phase/group delay is part of the learned response and is not removed.
    Only a caller's explicitly verified additional transport latency is compensated.
    """

    def __init__(self, stages, sample_rate, block_size=2048, warmup_seconds=0.25):
        if not stages or not 1 <= block_size <= 65536:
            raise ValueError("Choose a non-empty chain and valid block size")
        if not 0 <= warmup_seconds <= 30 or not math.isfinite(warmup_seconds):
            raise ValueError("Warmup must be finite, from 0 to 30 seconds")
        self.stages = list(stages)
        self.rate, self.block, self.warmup = (
            sample_rate,
            block_size,
            int(sample_rate * warmup_seconds),
        )
        self.receipts = [stage.receipt() for stage in stages]
        self.models = []
        try:
            for stage in stages:
                model = NativeModel(
                    stage.model, sample_rate, block_size, stage.size == "lite"
                )
                self.models.append(model)
                if model.info.get("sample_rate") != sample_rate:
                    raise ValueError(
                        "Model/WAV sample rates differ or model rate is unknown; implicit resampling is disabled"
                    )
                if stage.size == "lite" and not model.info.get("size_selection"):
                    raise ValueError("This model has no verified Lite branch")
                controls = model.info.get("controls", [])
                if set(stage.parameters) != {c["name"] for c in controls}:
                    raise ValueError(
                        "Specify every model control explicitly; static NAM needs none"
                    )
                values = []
                for control in controls:
                    value = stage.parameters[control["name"]]
                    if (
                        not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        or not control["min"] <= value <= control["max"]
                    ):
                        raise ValueError("Invalid fixed model control value")
                    positions = control.get("position_values") or []
                    if positions and value not in positions:
                        raise ValueError("Unknown discrete control position")
                    values.append(value)
                model.parameters(values)
            self.verify_models()
        except BaseException:
            self.close()
            raise

    def verify_models(self):
        if any(
            sha256(stage.model) != receipt["sha256"]
            for stage, receipt in zip(self.stages, self.receipts)
        ):
            raise ValueError("NAM model changed during processing")

    def close(self):
        for model in self.models:
            model.close()
        self.models = []

    def render(self, samples, cancel=None, progress=None):
        samples = np.asarray(samples, dtype=np.float32)
        if samples.ndim != 1:
            raise ValueError("Only mono captures are supported")
        levels(samples)
        if getattr(self, "_rendered", False):
            raise ValueError("Create a fresh chain for each capture")
        self._rendered = True
        samples = np.pad(samples, (self.warmup, 0))
        reports = []
        total = sum(len(samples) + stage.latency_samples for stage in self.stages)
        done = 0
        for stage, model in zip(self.stages, self.models):
            before = levels(samples[self.warmup :])
            incoming = np.pad(samples, (0, stage.latency_samples))
            output = np.empty_like(incoming)
            for start in range(0, len(incoming), self.block):
                check_cancel(cancel)
                block = incoming[start : start + self.block] * 10 ** (
                    stage.input_db / 20
                )
                output[start : start + len(block)] = model.process(block) * 10 ** (
                    stage.output_db / 20
                )
                done += len(block)
                if progress:
                    progress(min(1.0, done / total))
            samples = output[
                stage.latency_samples : stage.latency_samples + len(samples)
            ]
            reports.append(dict(before=before, after=levels(samples[self.warmup :])))
        self.verify_models()
        check_cancel(cancel)
        return samples[self.warmup :], reports


def render_audio(
    samples,
    sample_rate,
    stages,
    *,
    block_size=2048,
    warmup_seconds=0.25,
    cancel=None,
    progress=None,
):
    chain = OfflineChain(stages, sample_rate, block_size, warmup_seconds)
    try:
        output, reports = chain.render(samples, cancel, progress)
        return output, dict(
            stages=chain.receipts,
            levels=reports,
            sample_rate=sample_rate,
            frames=len(output),
            subtype="FLOAT",
            block_size=block_size,
            warmup_seconds=warmup_seconds,
            normalization="none",
            alignment="source delay retained; only declared transport latency compensated",
        )
    finally:
        chain.close()


def render_file(source, destination, stages, **kwargs):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError("Choose a new output file; originals are never overwritten")
    fingerprint = sha256(source)
    samples, rate = sf.read(source, dtype="float32", always_2d=True)
    if samples.shape[1] != 1:
        raise ValueError("Only mono capture WAVs are supported")
    output, receipt = render_audio(samples[:, 0], rate, stages, **kwargs)
    if sha256(source) != fingerprint:
        raise ValueError("Source audio changed during rendering")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents races and preserves out-of-range floating samples.
    with destination.open("xb") as stream:
        sf.write(stream, output, rate, format="WAV", subtype="FLOAT")
    receipt.update(
        source=str(source), source_sha256=fingerprint, output_sha256=sha256(destination)
    )
    return receipt
