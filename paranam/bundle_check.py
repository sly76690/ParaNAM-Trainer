"""Frozen-bundle verification without GUI, devices, projects or training."""

import json
from pathlib import Path
import sys
import tempfile
import types
import importlib.machinery


def run(destination):
    destination = Path(destination)
    result = {
        "ok": False,
        "audio_devices_used": False,
        "training_started": False,
        "gui_started": False,
    }
    try:

        def forbidden(*args, **kwargs):
            raise AssertionError(
                "Bundle check forbids audio devices, GUI launch and training"
            )

        # Never import PortAudio during packaging validation.
        sounddevice = types.ModuleType("sounddevice")
        sounddevice.__spec__ = importlib.machinery.ModuleSpec(
            "sounddevice", loader=None
        )
        for name in (
            "query_devices",
            "query_hostapis",
            "Stream",
            "InputStream",
            "OutputStream",
            "play",
            "rec",
            "playrec",
            "_initialize",
        ):
            setattr(sounddevice, name, forbidden)
        sys.modules["sounddevice"] = sounddevice
        import numpy as np
        import torch
        import pytorch_lightning

        pytorch_lightning.Trainer.fit = forbidden
        for optimizer in (torch.optim.Adam, torch.optim.AdamW, torch.optim.SGD):
            optimizer.step = forbidden
        from PySide6.QtCore import QLibraryInfo
        from . import __version__
        from . import training

        training.run_job = forbidden
        from .ui_preferences import UIPreferences
        from .wizard import WizardWindow
        from .virtual_reamp_ui import VirtualReampPage
        from .virtual_project_migration import validate_project
        from .playback import NativeModel, runtime_path
        from .signals import verify_assets

        verify_assets()
        assert "preserve_plan" in WizardWindow.navigate.__code__.co_varnames
        assert "open_project" in VirtualReampPage.finished.__code__.co_names
        assert "_successful" in VirtualReampPage.advance.__code__.co_names

        class EmptySettings:
            def value(self, *args):
                return ""

        class Preferences(UIPreferences):
            settings = EmptySettings()

        assert (
            Path(Preferences().projects_directory())
            == Path.home() / "Downloads" / "PNAM"
        )
        plugin = (
            Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))
            / "platforms"
            / "libqcocoa.dylib"
        )
        if sys.platform == "darwin":
            assert plugin.is_file(), f"Missing Cocoa platform plugin: {plugin}"
        with tempfile.TemporaryDirectory(prefix="paranam-bundle-check-") as temporary:
            model_path = Path(temporary) / "identity.nam"
            model_path.write_text(
                json.dumps(
                    dict(
                        version="0.5.4",
                        architecture="Linear",
                        config=dict(receptive_field=1, bias=False),
                        weights=[1.0],
                        sample_rate=48000,
                    )
                )
            )
            model = NativeModel(model_path, 48000, 64)
            try:
                signal = np.linspace(-0.2, 0.2, 32, dtype=np.float32)
                np.testing.assert_allclose(model.process(signal), signal, atol=1e-7)
            finally:
                model.close()
        manifest_path = Path(__file__).parent / "assets" / "sly-build.json"
        manifest = (
            json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        )
        if getattr(sys, "frozen", False):
            assert manifest.get("revision"), "Missing frozen release manifest"
        result.update(
            ok=True,
            version=__version__,
            manifest=manifest,
            torch=torch.__version__,
            native_dsp=runtime_path().name,
            offline_dsp_probe=True,
            pnam_projects_default=True,
            create_opens_train=True,
            progress_fix=True,
            migration_available=callable(validate_project),
            qt_cocoa_plugin=plugin.is_file(),
        )
    except Exception as error:
        import traceback

        result.update(error=str(error), traceback=traceback.format_exc())
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1
