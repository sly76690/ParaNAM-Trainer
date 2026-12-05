"""Independent audio fidelity measurements for parametric models."""

from dataclasses import dataclass, asdict
from pathlib import Path
import math

import numpy as np
import soundfile as sf

from scipy.signal import welch

from .sly_library import sha256


SPECTRAL_BANDS = (
    (40, 100),
    (100, 250),
    (250, 500),
    (500, 1000),
    (1000, 2000),
    (2000, 4000),
    (4000, 8000),
    (8000, 16000),
)


def rms(samples):
    return float(np.sqrt(np.mean(samples ** 2)))


def db(amplitude):
    return 20.0 * math.log10(
        max(float(amplitude), 1e-15)
    )


def esr(reference, candidate):

    energy = float(np.dot(reference, reference))

    if energy <= 1e-20:
        raise ValueError("Reference signal is silent")

    error = reference - candidate

    return float(np.dot(error, error) / energy)


def validate_signals(reference, candidate, rate):

    a = np.asarray(reference, dtype=np.float64)
    b = np.asarray(candidate, dtype=np.float64)

    if a.ndim != 1 or b.ndim != 1:
        raise ValueError("Mono audio required")

    if len(a) != len(b):
        raise ValueError("Signal lengths differ")

    if not isinstance(rate, int) or rate <= 0:
        raise ValueError("Invalid sample rate")

    if len(a) < 1024:
        raise ValueError("Insufficient audio samples")

    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("Non-finite audio samples")

    if rms(a) < 1e-8:
        raise ValueError("Reference signal is silent")

    return a, b


def optimal_alignment(a, b, max_lag=16):

    if (
        isinstance(max_lag, bool)
        or not isinstance(max_lag, int)
        or not 0 <= max_lag <= 256
    ):
        raise ValueError("Invalid alignment search range")

    if len(a) <= 2 * max_lag:
        raise ValueError("Alignment window too short")

    start = max_lag
    stop = len(a) - max_lag

    # Compare identical reference samples for every candidate lag.
    reference = a[start:stop]

    # Bounded deterministic search over representative samples.
    stride = max(1, len(reference) // 500000)

    scores = []

    for lag in range(-max_lag, max_lag + 1):

        candidate = b[start + lag:stop + lag]

        score = esr(
            reference[::stride],
            candidate[::stride],
        )

        scores.append((score, abs(lag), lag))

    # Confirm the best candidates against the complete signal.
    candidates = {
        row[2]
        for row in sorted(scores)[:5]
    }

    candidates.add(0)

    results = []

    for lag in candidates:

        candidate = b[start + lag:stop + lag]

        results.append((
            esr(reference, candidate),
            abs(lag),
            lag,
        ))

    _, _, best_lag = min(results)

    return (
        reference,
        b[start + best_lag:stop + best_lag],
        best_lag,
    )


@dataclass
class FidelityResult:

    sample_rate: int
    frames: int
    reference_peak_dbfs: float
    candidate_peak_dbfs: float
    reference_rms_dbfs: float
    candidate_rms_dbfs: float
    rms_difference_db: float
    unaligned_esr: float
    common_window_esr: float
    aligned_esr: float
    alignment_samples: int
    correlation: float | None
    spectral_delta_db: dict
    reference_clipping: bool
    candidate_clipping: bool
    warnings: list

    def to_dict(self):
        return asdict(self)


def compare_audio(
    reference,
    candidate,
    sample_rate,
    *,
    max_lag=16,
):

    a, b = validate_signals(
        reference,
        candidate,
        sample_rate,
    )

    raw_esr = esr(a, b)

    x, y, lag = optimal_alignment(
        a, b, max_lag
    )

    stop = len(b) - max_lag

    common_esr = esr(
        x,
        b[max_lag:stop],
    )

    aligned_esr = esr(x, y)

    peak_a = float(np.max(np.abs(a)))
    peak_b = float(np.max(np.abs(b)))

    warnings = []

    if peak_a >= 0.999:
        warnings.append("Reference clipping risk")

    if peak_b >= 0.999:
        warnings.append("Candidate clipping risk")

    if rms(b) < 1e-8:
        warnings.append("Candidate is silent")

    if max_lag and abs(lag) == max_lag:
        warnings.append("Alignment search boundary reached")

    correlation = None

    if np.std(x) > 1e-12 and np.std(y) > 1e-12:

        correlation = float(
            np.corrcoef(x, y)[0, 1]
        )

    nperseg = min(8192, len(x))

    f, pa = welch(
        x, fs=sample_rate, nperseg=nperseg
    )

    _, pb = welch(
        y, fs=sample_rate, nperseg=nperseg
    )

    spectrum = {}

    for low, high in SPECTRAL_BANDS:

        key = f"{low}-{high}"

        if high > sample_rate / 2:

            spectrum[key] = None
            continue

        mask = (f >= low) & (f < high)

        power_a = float(pa[mask].sum())
        power_b = float(pb[mask].sum())

        if power_a <= 1e-20:

            spectrum[key] = None

        else:

            spectrum[key] = float(
                10 * np.log10(
                    max(power_b, 1e-30) / power_a
                )
            )

    return FidelityResult(
        sample_rate=sample_rate,
        frames=len(a),
        reference_peak_dbfs=db(peak_a),
        candidate_peak_dbfs=db(peak_b),
        reference_rms_dbfs=db(rms(a)),
        candidate_rms_dbfs=db(rms(b)),
        rms_difference_db=db(rms(b) / rms(a)),
        unaligned_esr=raw_esr,
        common_window_esr=common_esr,
        aligned_esr=aligned_esr,
        alignment_samples=lag,
        correlation=correlation,
        spectral_delta_db=spectrum,
        reference_clipping=peak_a >= 0.999,
        candidate_clipping=peak_b >= 0.999,
        warnings=warnings,
    )


def compare_files(reference, candidate, **kwargs):

    reference = Path(reference)
    candidate = Path(candidate)

    hashes = {
        "reference_sha256": sha256(reference),
        "candidate_sha256": sha256(candidate),
    }

    a, sr_a = sf.read(reference, dtype="float64")
    b, sr_b = sf.read(candidate, dtype="float64")

    if sr_a != sr_b:
        raise ValueError("Sample rates differ")

    result = compare_audio(
        a, b, sr_a, **kwargs
    )

    if (
        sha256(reference) != hashes["reference_sha256"]
        or sha256(candidate) != hashes["candidate_sha256"]
    ):
        raise ValueError("Audio changed during comparison")

    return {
        "schema_version": 1,
        **hashes,
        "metrics": result.to_dict(),
    }
