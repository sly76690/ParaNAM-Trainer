"""Experimental native project materialization for progressive enrichment."""

from pathlib import Path
from copy import deepcopy
from collections import Counter
import tempfile
import shutil

from nam.capture.project import CaptureProject

from . import storage
from .workspace import Workspace
from .capture_manager import (
    CaptureManager,
    safe_path,
    validate_native_coordinates,
    combination_key,
)
from .capture_merge import preview, timing_verified, digest
from .sly_library import CaptureLibrary
from .progressive_integrity import verify_library_capture
from .acquisition_session_store import fingerprint
from .rig_context import RigContext
from .rig_context_registry import RigContextRegistry
from .rig_context_binding import (
    active_reference,
    resolve_reference,
    clear_active_context,
)


def prepare_project(
    source_directory,
    session,
    catalogue_project_id,
    staging_parent,
):

    profile = storage.active()

    root = storage.guarded(
        Path(source_directory), profile.mounts
    ).resolve()

    parent = storage.guarded(
        Path(staging_parent), profile.mounts
    ).resolve()

    if (
        parent == root
        or parent.is_relative_to(root)
    ):
        raise ValueError("Staging must be independent of source")

    review = preview([root])
    source = review.sources[0]
    project = source.project

    if fingerprint(project.model_dump(mode="json")) != (
        session["source_fingerprint"]
    ):
        raise ValueError("Source metadata changed")

    if (
        project.capture_type != "parametric"
        or project.plan_rules
        or project.muted_settings
        or project.avoided_settings
        or project.output_gain
        or project.output_gain_state
    ):
        raise ValueError(
            "Complex project requires a dedicated adapter"
        )

    if source.problems:
        raise ValueError(str(source.problems))

    registry = RigContextRegistry()

    context = resolve_reference(
        active_reference(project, registry),
        registry,
    )

    target_context = RigContext.from_dict(
        session["target_context"]
    )

    target = CaptureProject.model_validate(
        session["target_project"]
    )

    if target_context.parent_id != context.context_id:
        raise ValueError("Rig context lineage differs")

    if (
        target_context.hardware != context.hardware
        or target_context.signal_chain != context.signal_chain
        or target_context.calibration != context.calibration
    ):
        raise ValueError("Rig context changed")

    promoted = (
        set(target_context.variable_settings)
        - set(context.variable_settings)
    )

    if (
        not promoted
        or not promoted <= set(context.fixed_settings)
        or set(target_context.variable_settings)
        != set(c.name for c in target.control_specs())
        or target_context.fixed_settings != {
            name: value
            for name, value in context.fixed_settings.items()
            if name not in promoted
        }
    ):
        raise ValueError("Invalid parameter promotion")

    library = CaptureLibrary()
    catalogue_before = library.read_bytes()

    receipts = []
    entries = []
    seen = set()

    def validate_point(split, point):

        checked = validate_native_coordinates(target, point)

        if checked != point:
            raise ValueError("Coordinate modification refused")

        key = combination_key(target, checked, split)

        if key in seen:
            raise ValueError("Duplicate coordinate")

        seen.add(key)

    for offset, row in enumerate(review.rows):

        original = project.entries[offset]
        entry = row["entry"].model_copy(deep=True)

        if (
            row["kind"] != "compatible"
            or row["issues"]
            or original.status != "captured"
            or original.synthetic_mute
            or original.split not in ("train", "validation")
            or "virtual_reamp" in original.user_metadata
            or project.classification_for_entry(original)
            is not None
            or not timing_verified(entry, row["wav"])
            or entry.capture_input is None
            or entry.capture_window is None
        ):
            raise ValueError(
                f"Historical recording rejected: {offset}"
            )

        identity = f"{catalogue_project_id}:{offset}"

        integrity = verify_library_capture(
            library, identity, expected_entry=original
        )

        path = safe_path(root, original.y_path)

        if (
            integrity.status != "output_verified"
            or digest(path) != integrity.recording_sha256
        ):
            raise ValueError(
                f"Historical integrity failure: {offset}"
            )

        entry.params.update({
            name: context.fixed_settings[name]
            for name in promoted
        })

        validate_point(entry.split, entry.params)

        entry.user_metadata["sly_progressive_origin"] = {
            "origin": "historical_physical",
            "source_capture": identity,
            "source_context": context.context_id,
            "original_coordinates": dict(original.params),
            "recording_sha256": integrity.recording_sha256,
            "qualification": "audio_qualified",
            "analog_reproducibility": "pending",
        }

        receipts.append({
            "source": original.y_path,
            "destination": entry.y_path,
            "sha256": integrity.recording_sha256,
        })

        entries.append(entry)

    for split in ("train", "validation"):
        for point in session["plan"][split]:
            validate_point(split, point)

    if not parent.is_dir():
        raise ValueError("Staging parent does not exist")

    directory = Path(tempfile.mkdtemp(
        prefix="SLY_PROGRESSIVE_STAGE_",
        dir=parent,
    ))

    try:

        target.name = (
            project.name + "_Progressive_Bass_STAGE"
        )

        target.entries = entries
        target.unused_recordings = {}
        target.capture_mark_history = []
        target.dynamic_capture_counter = 0

        clear_active_context(target)

        target.user_metadata["sly_progressive_session"] = {
            "session_id": session["session_id"],
            "source_fingerprint": session["source_fingerprint"],
            "target_context": target_context.to_dict(),
            "analog_reproducibility": "pending",
            "status": "staging_only",
        }

        required_files = {
            target.train_input,
            target.validation_input,
        }

        for entry in entries:
            required_files.add(entry.capture_input)
            required_files.add(entry.y_path)

        for relative in required_files:

            original = safe_path(root, relative)
            destination = safe_path(directory, relative)

            destination.parent.mkdir(
                parents=True, exist_ok=True
            )

            expected = source.files.get(relative)

            if expected is None:
                raise ValueError(
                    f"File absent from source inventory: {relative}"
                )

            shutil.copy2(original, destination)

            if digest(destination) != expected:
                raise ValueError("Copied asset integrity failure")

        ws = Workspace.__new__(Workspace)
        ws.directory = directory
        ws.project = target
        ws.preferences = deepcopy(source.preferences)

        for key in (
            "_queue_source_project",
            "_retrain_source_job",
            "pending_calibration",
        ):
            ws.preferences.pop(key, None)

        ws.draft_controls = [
            control.to_dict()
            for control in target.control_specs()
        ]

        total_train = (
            sum(e.split == "train" for e in entries)
            + len(session["plan"]["train"])
        )

        target.n_train_lhs = total_train

        ws.preferences.update(
            capture_type="parametric",
            capture_level_dbfs=target.capture_level_dbfs,
            n_train=total_train,
            seed=target.seed,
            lhs_method=target.lhs_method,
            validation_method=target.validation_method,
            corners=target.include_initial_corners,
            draft_plan_rules=[],
        )

        if target.include_default_as_additional_capture is not None:
            ws.preferences["include_default_as_additional_capture"] = (
                target.include_default_as_additional_capture
            )

        additions = [
            (split, point)
            for split in ("train", "validation")
            for point in session["plan"][split]
        ]

        CaptureManager(ws).add(additions)

        reopened = Workspace(directory)

        if reopened.plan_changed():
            raise ValueError(
                "Native workspace reports a changed plan"
            )

        counts = Counter(
            (entry.split, entry.status)
            for entry in reopened.project.entries
        )

        if len(reopened.project.entries) != (
            len(entries) + len(additions)
        ):
            raise ValueError("Unexpected capture count")

        if reopened.training_ready():
            raise ValueError("Incomplete project is training-ready")

        if library.read_bytes() != catalogue_before:
            raise ValueError("Source catalogue changed")

        for relative, expected in source.files.items():
            if digest(safe_path(root, relative)) != expected:
                raise ValueError("Source file changed")

        return directory, counts

    except BaseException:
        shutil.rmtree(directory)
        raise
