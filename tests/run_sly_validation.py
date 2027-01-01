"""Reproducible SLY offline regressions. Never launches the application or training."""

from __future__ import annotations
import argparse
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--report-dir", type=Path)
args = parser.parse_args()
report = (
    args.report_dir or Path(tempfile.mkdtemp(prefix="paranam-sly-validation-"))
).resolve()
report.mkdir(parents=True, exist_ok=True)
files = [
    "tests/paranam/test_sly_capture_manager.py",
    "tests/paranam/test_sly_library.py",
    "tests/paranam/test_virtual_reamp.py",
    "tests/paranam/test_virtual_dataset.py",
    "tests/paranam/test_virtual_reamp_ui.py",
    "tests/paranam/test_virtual_project_migration.py",
]
files += [
    "tests/capture/" + f + ".py"
    for f in [
        "test_params",
        "test_switch_controls",
        "test_planner",
        "test_project",
        "test_export",
        "test_farthest_validation",
        "test_lhs_methods",
        "test_auto_recommendations",
    ]
]
files += [
    "tests/parametric/" + f + ".py"
    for f in ["test_spec", "test_active_learning_params", "test_export"]
]
files += [
    "tests/paranam/" + f + ".py"
    for f in [
        "test_workspace",
        "test_project_files",
        "test_plan_rules",
        "test_control_planning063",
        "test_capture_order",
        "test_capture_control_order",
        "test_legacy_plan_migration",
        "test_control_dialog_knob",
        "test_synthetic_mute_beta3",
        "test_mute_training_modes",
        "test_model_editor",
        "test_model_editor_ui",
        "test_validation_reference",
        "test_projects_metadata073",
        "test_recovery",
        "test_checkpoint_selection",
        "test_live_epoch_targets",
        "test_hypera2_defaults059",
        "test_wizard",
        "test_release_080",
        "test_selection_colors",
    ]
]
# Native DSP only: no audio playback worker or device route.
files += [
    "tests/paranam/test_playback.py::" + name
    for name in (
        "test_native_full_lite_multiple_switch_combinations_and_calibration",
        "test_compare_outer_calibration_and_selected_loudness_for_both_model_types",
        "test_compare_uses_plugin_weight_update_cadence_while_controls_move",
    )
]
queue = "tests/paranam/test_queue.py"
for node in ast.parse((root / queue).read_text()).body:
    if (
        isinstance(node, ast.FunctionDef)
        and node.name.startswith("test_")
        and node.name
        not in [
            "test_checkpoint_resume_after_first_epoch_survives_project_edits",
            "test_actual_queue_worker_finishes_and_resumes_its_frozen_instance",
        ]
    ):
        files.append(queue + "::" + node.name)
# HyperA2 Full + Lite/export tests only; no gradient/optimizer tests.
hyper = "tests/parametric/test_hyper_a2.py"
for node in ast.parse((root / hyper).read_text()).body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
        code = ast.unparse(node)
        if any(
            word in code
            for word in [
                "backward(",
                "optimizer",
                "training_step",
                "Trainer(",
                "training_epoch",
            ]
        ):
            continue
        files.append(hyper + "::" + node.name)
# Exclude tests which deliberately launch real model training; guards remain on.
safe_files = []
for target in files:
    if "::" in target:
        safe_files.append(target)
        continue
    source = (root / target).read_text()
    if "training.run_job(" not in source and ".fit(" not in source:
        safe_files.append(target)
        continue
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            code = ast.unparse(node)
            if "training.run_job(" not in code and ".fit(" not in code:
                safe_files.append(target + "::" + node.name)
files = safe_files

env = dict(
    os.environ,
    QT_QPA_PLATFORM="offscreen",
    PARANAM_DISABLE_UPDATE_CHECK="1",
    OMP_NUM_THREADS="1",
    VECLIB_MAXIMUM_THREADS="1",
    PYTHONDONTWRITEBYTECODE="1",
    PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
    MPLCONFIGDIR=str(report / "mpl"),
    NUMBA_CACHE_DIR=str(report / "numba"),
    PARANAM_QUEUE_ROOT=str(report / "queue"),
    PARANAM_STORAGE_CONFIG=str(report / "storage.json"),
    PARANAM_SLY_DATA_ROOT=str(report / "data"),
    PYTHONPATH=str(root),
)
command = [
    sys.executable,
    "-m",
    "pytest",
    "-q",
    "--maxfail=0",
    "-p",
    "no:cacheprovider",
    "-p",
    "tests.sly_offline_guard",
    "-p",
    "pytest_mock",
    "--junitxml=" + str(report / "results.xml"),
    *files,
]
(report / "command.json").write_text(json.dumps(command, indent=2))
with (report / "pytest.log").open("w") as output:
    result = subprocess.run(
        command, cwd=root, env=env, stdout=output, stderr=subprocess.STDOUT
    )
log = (report / "pytest.log").read_text()
print(log[:15000] if len(log) > 20000 else log)
print("Exit code:", result.returncode)
print("Reports:", report)
sys.exit(result.returncode)
