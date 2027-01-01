"""Read-only native project context importer."""

from copy import deepcopy
from collections import Counter
import json

from .rig_context import RigContext
from .rig_templates import create_from_template


CALIBRATION_KEYS = (
    "capture_level_dbfs",
    "sample_rate",
    "input_level_dbu",
    "output_level_dbu",
    "alignment_reference",
    "alignment_lead_samples",
    "output_gain",
)


def read_project_metadata(workspace):

    path = workspace.directory / "capture_project.json"

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def describe_control(control):

    description = {
        key: deepcopy(value)
        for key, value in control.items()
    }

    return description


def capture_provenance(data):

    counts = Counter()

    for entry in data.get("entries", []):

        if entry.get("status") != "captured":
            counts["not_captured"] += 1
            continue

        metadata = entry.get("user_metadata") or {}

        if entry.get("synthetic_mute"):
            counts["synthetic"] += 1

        elif "virtual_reamp" in metadata:
            counts["virtual"] += 1

        elif (
            metadata.get("sly_rig_context", {}).get("origin")
            == "physical"
        ):
            counts["physical"] += 1

        else:
            counts["legacy_unclassified"] += 1

        counts[entry.get("split", "unknown_split")] += 1

    return {
        "total_entries": len(data.get("entries", [])),
        "counts": dict(counts),
        "virtual_reamp": deepcopy(
            data.get("user_metadata", {}).get(
                "virtual_reamp"
            )
        ),
    }


def import_project_data(data, template_id="generic"):

    metadata = data.get("user_metadata") or {}

    controls = [
        describe_control(control)
        for control in data.get("knobs", [])
    ]

    variables = [
        control["name"] for control in controls
    ]

    template = create_from_template(
        template_id,
        variables,
    )

    hardware = []

    device = {
        key: metadata[source]
        for key, source in (
            ("make", "gear_make"),
            ("model", "gear_model"),
            ("type", "gear_type"),
        )
        if metadata.get(source)
    }

    if device:
        hardware.append(device)

    elif template.hardware:
        hardware = deepcopy(template.hardware)

    calibration = {
        key: deepcopy(data[key])
        for key in CALIBRATION_KEYS
        if key in data
    }

    provenance = capture_provenance(data)

    evidence = [
        "Imported from native capture_project.json.",
        "Historical information requires manual review.",
    ]

    notes = metadata.get("notes")

    if notes:
        evidence.append(str(notes))

    context = RigContext(
        name=data.get("name") or "Imported project",
        hardware=hardware,
        fixed_settings={},
        variable_settings=variables,
        unknown_settings=template.unknown_settings,
        signal_chain=[],
        calibration=calibration,
        evidence=evidence,
        verification="unverified",
    ).validate()

    return {
        "context": context,
        "controls": controls,
        "provenance": provenance,
        "historical_notes": notes or "",
        "audio_configuration": deepcopy(
            data.get("audio", {})
        ),
        "project_name": data.get("name"),
    }


def import_current_project(
    workspace,
    template_id="generic",
):

    return import_project_data(
        read_project_metadata(workspace),
        template_id,
    )
