"""Actual native DSP inference; no audio devices, optimizers or Trainer."""

import json
from pathlib import Path
import numpy as np
import pytest
import soundfile as sf
from paranam.virtual_reamp import Stage, render_audio, render_file, Cancelled

ROOT = Path(__file__).resolve().parents[2]
IDENTITY = ROOT / "tests/resources/models/identity/linear_1.nam"


def test_native_blocks_gain_dynamic_range_and_no_normalization():
    x = np.random.default_rng(5).normal(0, 0.01, 4097).astype("float32")
    stage = Stage(str(IDENTITY), input_db=6, output_db=-2)
    a, receipt = render_audio(x, 48000, [stage], block_size=61)
    b, _ = render_audio(x, 48000, [stage], block_size=512)
    quiet, _ = render_audio(x / 10, 48000, [stage])
    np.testing.assert_allclose(a, x * 10 ** (0.2), rtol=2e-6, atol=1e-7)
    np.testing.assert_allclose(a, b, atol=1e-7)
    np.testing.assert_allclose(a / 10, quiet, atol=1e-7)
    assert receipt["normalization"] == "none"


def test_native_file_float_resolution_original_integrity_and_no_overwrite(tmp_path):
    source, target = tmp_path / "x.wav", tmp_path / "y.wav"
    sf.write(source, np.array([0.125, -0.25, 0.5]), 48000, subtype="PCM_24")
    before = source.read_bytes()
    receipt = render_file(source, target, [Stage(str(IDENTITY), output_db=12)])
    assert sf.info(target).subtype == "FLOAT"
    assert sf.info(target).samplerate == 48000
    assert sf.info(target).frames == 3
    assert receipt["levels"][0]["after"]["clipped_samples"] == 1
    assert np.max(sf.read(target)[0]) > 1
    assert source.read_bytes() == before
    with pytest.raises(ValueError, match="new output"):
        render_file(source, target, [Stage(str(IDENTITY))])


def test_reject_unknown_architecture_rate_and_unavailable_lite(tmp_path):
    model = tmp_path / "bad.nam"
    raw = json.loads(IDENTITY.read_text())
    raw["architecture"] = "NotANamArchitecture"
    model.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        render_audio(np.ones(32), 48000, [Stage(str(model))])
    with pytest.raises(ValueError, match="sample rates"):
        render_audio(np.ones(32), 44100, [Stage(str(IDENTITY))])
    with pytest.raises(ValueError, match="Lite"):
        render_audio(np.ones(32), 48000, [Stage(str(IDENTITY), size="lite")])


def test_declared_latency_and_series_reference(tmp_path):
    model = tmp_path / "delay.nam"
    raw = json.loads(IDENTITY.read_text())
    raw["config"]["receptive_field"] = 2
    raw["weights"] = [0.0, 1.0]
    model.write_text(json.dumps(raw))
    x = np.random.default_rng(9).normal(0, 0.1, 300).astype("float32")
    delayed, _ = render_audio(x, 48000, [Stage(str(model))], warmup_seconds=0)
    np.testing.assert_allclose(delayed[1:], x[:-1], atol=1e-7)
    compensated, _ = render_audio(x, 48000, [Stage(str(model), latency_samples=1)])
    np.testing.assert_allclose(compensated, x, atol=1e-7)
    stages = [
        Stage(str(IDENTITY), input_db=3),
        Stage(str(IDENTITY), input_db=-1, output_db=2),
    ]
    actual, _ = render_audio(x, 48000, stages)
    np.testing.assert_allclose(actual, x * 10 ** (0.2), atol=1e-7)


def test_cancel_and_bad_values():
    with pytest.raises(Cancelled):
        render_audio(np.ones(1000), 48000, [Stage(str(IDENTITY))], cancel=lambda: True)
    with pytest.raises(ValueError):
        Stage(str(IDENTITY), input_db=float("nan"))
    with pytest.raises(ValueError):
        render_audio(np.array([float("inf")]), 48000, [Stage(str(IDENTITY))])


def test_actual_hyper_a2_full_and_lite_no_training(tmp_path):
    import torch
    from nam.models.parametric import HyperA2, export_parametric

    torch.set_num_threads(1)
    torch.manual_seed(23)
    model = HyperA2.init_from_config(
        dict(
            sample_rate=48000,
            params=[dict(name="Gain", type="continuous", min=0, max=10, default=5)],
            hypernet=dict(hidden_sizes=[4], mode="full", selector={}),
        )
    ).eval()
    export_parametric(model, tmp_path)
    path = tmp_path / "model.pnam"
    x = np.random.default_rng(2).normal(0, 0.02, 256).astype("float32")
    for size in ("full", "lite"):
        stage = Stage(str(path), size=size, parameters={"Gain": 5.0})
        a, _ = render_audio(x, 48000, [stage], block_size=43, warmup_seconds=0)
        b, _ = render_audio(x, 48000, [stage], block_size=128, warmup_seconds=0)
        np.testing.assert_allclose(a, b, atol=2e-6, rtol=1e-4)
        model.set_size(size)
        with torch.inference_mode():
            expected = model(torch.from_numpy(x), torch.tensor([5.0])).numpy()
        np.testing.assert_allclose(a, expected, atol=2e-6, rtol=1e-4)


def test_actual_static_a2_nam_full_lite(tmp_path):
    import torch
    from nam.models.parametric import HyperA2

    torch.set_num_threads(1)
    torch.manual_seed(32)
    model = HyperA2.init_from_config(
        dict(
            sample_rate=48000,
            params=[dict(name="Gain", type="continuous", min=0, max=10, default=5)],
            hypernet=dict(hidden_sizes=[4], mode="full", selector={}),
        )
    ).eval()
    model.bake(torch.tensor([5.0])).export(tmp_path)
    filename = tmp_path / "model.nam"
    assert json.loads(filename.read_text())["architecture"] == "SlimmableContainer"
    x = np.random.default_rng(4).normal(0, 0.02, 300).astype("float32")
    for size in ("full", "lite"):
        actual, _ = render_audio(
            x, 48000, [Stage(str(filename), size=size)], block_size=37, warmup_seconds=0
        )
        model.set_size(size)
        with torch.inference_mode():
            expected = model(torch.from_numpy(x), torch.tensor([5.0])).numpy()
        np.testing.assert_allclose(actual, expected, rtol=1e-4, atol=2e-6)


def test_serial_actual_a2_reference_with_intermediate_gains(tmp_path):
    import torch
    from nam.models.parametric import HyperA2

    torch.set_num_threads(1)
    torch.manual_seed(71)
    model = HyperA2.init_from_config(
        dict(
            sample_rate=48000,
            params=[dict(name="Gain", type="continuous", min=0, max=10, default=5)],
            hypernet=dict(hidden_sizes=[4], mode="full", selector={}),
        )
    ).eval()
    model.bake(torch.tensor([5.0])).export(tmp_path)
    filename = tmp_path / "model.nam"
    x = np.random.default_rng(54).normal(0, 0.2, 700).astype("float32")
    chain = [
        Stage(str(filename), size="full", input_db=3, output_db=-2),
        Stage(str(filename), size="lite", input_db=1, output_db=2),
    ]
    actual, _ = render_audio(x, 48000, chain, block_size=61, warmup_seconds=0)
    with torch.inference_mode():
        model.set_size("full")
        first = model(
            torch.from_numpy(x * 10 ** (3 / 20)), torch.tensor([5.0])
        ) * 10 ** (-2 / 20)
        model.set_size("lite")
        expected = (
            model(first * 10 ** (1 / 20), torch.tensor([5.0])) * 10 ** (2 / 20)
        ).numpy()
    np.testing.assert_allclose(actual, expected, atol=2e-6, rtol=2e-4)
