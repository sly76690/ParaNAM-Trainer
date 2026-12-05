"""Regression tests for independent fidelity measurement."""

import numpy as np
import pytest
import soundfile as sf

from paranam.parametric_validation import (
    compare_audio,
    compare_files,
)


@pytest.fixture
def signal():

    return np.random.default_rng(938).normal(
        0, 0.08, 16384
    )


def test_identical_audio(signal):

    result = compare_audio(signal, signal, 48000)

    assert result.aligned_esr == 0
    assert result.alignment_samples == 0
    assert result.correlation == pytest.approx(1)


def test_gain_difference(signal):

    result = compare_audio(
        signal, signal * 0.5, 48000
    )

    assert result.rms_difference_db == pytest.approx(
        -6.020599913
    )

    assert result.unaligned_esr == pytest.approx(0.25)


@pytest.mark.parametrize("delay", [-7, -1, 1, 7])
def test_alignment(signal, delay):

    candidate = np.roll(signal, delay)

    result = compare_audio(signal, candidate, 48000)

    assert result.alignment_samples == delay
    assert result.aligned_esr == pytest.approx(0)


def test_alignment_cannot_worsen_common_window(signal):

    candidate = signal + 0.002

    result = compare_audio(signal, candidate, 48000)

    assert result.aligned_esr <= result.common_window_esr


def test_no_normalization(signal):

    result = compare_audio(
        signal, signal * 0.8, 48000
    )

    assert result.unaligned_esr == pytest.approx(0.04)


def test_silent_reference(signal):

    with pytest.raises(ValueError, match="silent"):

        compare_audio(
            np.zeros_like(signal), signal, 48000
        )


def test_silent_candidate(signal):

    result = compare_audio(
        signal, np.zeros_like(signal), 48000
    )

    assert result.unaligned_esr == pytest.approx(1)
    assert result.correlation is None
    assert "Candidate is silent" in result.warnings


def test_length_mismatch(signal):

    with pytest.raises(ValueError, match="lengths"):

        compare_audio(signal, signal[:-1], 48000)


def test_stereo_rejected(signal):

    with pytest.raises(ValueError, match="Mono"):

        compare_audio(
            np.column_stack((signal, signal)),
            signal,
            48000,
        )


def test_nonfinite_rejected(signal):

    signal[0] = np.nan

    with pytest.raises(ValueError, match="Non-finite"):

        compare_audio(signal, signal, 48000)


def test_spectral_gain(signal):

    result = compare_audio(
        signal, signal * 0.5, 48000
    )

    for value in result.spectral_delta_db.values():

        assert value == pytest.approx(-6.020599913)


def test_clipping_detected(signal):

    candidate = signal.copy()
    candidate[100] = 1.0

    result = compare_audio(signal, candidate, 48000)

    assert result.candidate_clipping


def test_no_mutation(signal):

    before = signal.copy()

    compare_audio(signal, signal, 48000)

    np.testing.assert_array_equal(signal, before)


def test_file_integrity(tmp_path, signal):

    a = tmp_path / "reference.wav"
    b = tmp_path / "candidate.wav"

    sf.write(a, signal, 48000, subtype="FLOAT")
    sf.write(b, signal, 48000, subtype="FLOAT")

    original = a.read_bytes(), b.read_bytes()

    result = compare_files(a, b)

    assert result["metrics"]["aligned_esr"] == 0

    assert (
        result["reference_sha256"]
        == result["candidate_sha256"]
    )

    assert (a.read_bytes(), b.read_bytes()) == original


def test_sample_rate_mismatch(tmp_path, signal):

    a = tmp_path / "a.wav"
    b = tmp_path / "b.wav"

    sf.write(a, signal, 48000)
    sf.write(b, signal, 44100)

    with pytest.raises(ValueError, match="Sample rates"):

        compare_files(a, b)
