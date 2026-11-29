from pathlib import Path
import threading
from types import SimpleNamespace
from PySide6.QtGui import QCloseEvent
from tests.paranam.test_sly_capture_manager import native, recorded
from tests.paranam.test_virtual_reamp import IDENTITY
from paranam.virtual_reamp import Stage
from paranam.virtual_reamp_ui import ReampWorker


def test_virtual_page_added_without_moving_native_pages(window):
    assert window.pages.count() == 9
    assert window.steps[6] is window.settings_button
    assert window.steps[7] is window.editor_button
    assert window.steps[8] is window.virtual_reamp_button
    window.navigate(8)
    assert window.pages.currentIndex() == 8 and window.virtual_reamp_button.isChecked()
    page = window.virtual_page
    assert {b.text() for b in page.actions.values()} == {
        "Preview Audio",
        "Analyze Levels",
        "Generate Virtual Captures",
        "Create Derived Project",
    }
    page.add_stage(Stage(str(IDENTITY), input_db=3))
    page.add_stage(Stage(str(IDENTITY), output_db=-2))
    page.chain.setCurrentCell(1, 0)
    page.move_stage(-1)
    assert page.stages()[0].output_db == -2 and page.stages()[1].input_db == 3
    page.worker = SimpleNamespace(stopping=threading.Event())
    assert window.busy()
    event = QCloseEvent()
    window.closeEvent(event)
    assert not event.isAccepted() and page.worker.stopping.is_set()
    page.worker = None


def test_preview_analysis_and_generation_workers_are_offline(window, native, tmp_path):
    recorded(native, 6)
    recorded(native, 7, split="validation")
    reports = []
    errors = []

    def work(operation):
        worker = ReampWorker(
            operation,
            native.directory,
            tmp_path / "derived",
            [Stage(str(IDENTITY))],
            library_root=tmp_path / "central",
        )
        worker.result.connect(reports.append)
        worker.failed.connect(errors.append)
        worker.run()  # Synchronous test: actual DSP, never starts a hardware/thread worker.
        assert not errors
        return reports[-1]

    preview = work("preview")
    assert Path(preview["captures"][0]["preview"]).is_file()
    assert preview["playback"].startswith("not started")
    assert not (tmp_path / "derived").exists()
    assert work("analyze")["status"] == "analyzed"
    generated = work("generate")
    assert generated["status"] == "rendered" and generated["completed"] == 2
    assert not (tmp_path / "derived" / "capture_project.json").exists()
    assert work("create")["status"] == "complete"
    assert (tmp_path / "derived" / "capture_project.json").is_file()
    page = window.virtual_page
    page.completed(generated)
    assert page.create_ready
    page.completed(dict(status="analyzed", clipping_warning=True))
    assert "Clipping warning" in page.status.text()
    assert "No training" in page.status.text()
