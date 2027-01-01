from pathlib import Path
import threading
from types import SimpleNamespace
from PySide6.QtGui import QCloseEvent
from tests.paranam.test_sly_capture_manager import native, recorded
from tests.paranam.test_virtual_reamp import IDENTITY
from paranam.virtual_reamp import Stage
from paranam.virtual_reamp_ui import ReampWorker


def test_virtual_page_added_without_moving_native_pages(window):
    assert window.pages.count() == 10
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


def test_project_picker_uses_pnam_and_remembers_work_directory(
    window, tmp_path, monkeypatch
):
    from paranam import ui_preferences

    window.settings.setValue("last_directory", str(Path.home() / "Documents"))
    expected = Path.home() / "Downloads" / "PNAM"
    assert Path(window.projects_directory()) == expected
    source = tmp_path / "PNAM" / "Source"
    source.mkdir(parents=True)
    seen = []

    def choose(parent, title, directory):
        seen.append(directory)
        return str(source)

    monkeypatch.setattr(ui_preferences.QFileDialog, "getExistingDirectory", choose)
    window.virtual_page.choose_source()
    assert Path(seen[0]) == expected
    assert (
        Path(window.virtual_page.destination.text()) == source.parent / "Source_Virtual"
    )
    assert Path(window.projects_directory()) == source.parent
    window.settings.sync()
    from PySide6.QtCore import QSettings

    restored = QSettings(window.settings.fileName(), QSettings.Format.IniFormat)
    assert Path(restored.value("sly_projects_directory")) == source.parent


def test_create_keeps_progress_and_opens_train_after_worker_finishes(
    window, tmp_path, monkeypatch
):
    from paranam.virtual_reamp_ui import ReampWorker

    page = window.virtual_page
    page.source.setText(str(tmp_path / "source"))
    page.destination.setText(str(tmp_path / "derived"))
    page.add_stage(Stage(str(IDENTITY)))
    opened = []

    def opened_project(path, *, train=False):
        assert not window.busy()
        opened.append((path, train))
        return True

    monkeypatch.setattr(window, "open_project", opened_project)
    monkeypatch.setattr(ReampWorker, "start", lambda self: None)
    page.progress.setValue(100)
    page.start("create")
    assert page.progress.value() == 100
    page.completed(dict(status="complete", destination=str(tmp_path / "derived")))
    assert not opened
    page.finished()
    assert opened == [(tmp_path / "derived", True)]
    assert page.progress.value() == 100
    page.advance(0, "stale signal")
    assert page.progress.value() == 100
    page.failure("publication failed")
    page.finished()
    assert len(opened) == 1


def test_open_derived_project_loads_train_without_plan_or_training(
    window, workspace, monkeypatch
):
    def forbidden(*args, **kwargs):
        raise AssertionError("No plan regeneration or training is allowed")

    monkeypatch.setattr(window, "apply_plan", forbidden)
    assert window.open_project(workspace.directory, train=True)
    assert window.workspace.directory == workspace.directory
    assert window.pages.currentIndex() == 3


def test_legacy_documents_projects_never_become_new_project_default(
    window, monkeypatch
):
    legacy = Path.home() / "Documents" / "ParaNAM Trainer SLY" / "Projects"
    is_dir = Path.is_dir
    monkeypatch.setattr(
        Path, "is_dir", lambda self: True if self == legacy else is_dir(self)
    )
    window.settings.setValue("sly_projects_directory", str(legacy))
    assert Path(window.projects_directory()) == Path.home() / "Downloads" / "PNAM"
    window.remember_project_directory(legacy / "Old_Virtual", project=True)
    assert (
        Path(window.settings.value("sly_projects_directory"))
        == Path.home() / "Downloads" / "PNAM"
    )
