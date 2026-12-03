"""Read-only native capture tracking for SLY Trainer."""

from collections import Counter

from . import storage
from .capture_manager import capture_state, safe_path


def capture_rows(workspace):
    """Inspect native capture entries without modifying the project."""
    project = workspace.project
    rows = []

    for entry in project.entries:
        state = capture_state(entry)
        classification = project.classification_for_entry(entry)
        exists = None

        if entry.status == "captured" and not entry.synthetic_mute:
            try:
                path = safe_path(workspace.directory, entry.y_path)
                path = storage.guarded(path, storage.active().mounts)
                path.stat()
                exists = path.is_file()
            except FileNotFoundError:
                exists = False
            except (OSError, ValueError):
                state = "unavailable"

            if exists is False:
                state = "missing_file"

        if state not in ("missing_file", "unavailable"):
            if classification == "avoid":
                if state not in ("excluded", "skipped", "error"):
                    state = "excluded"
            elif classification == "mute":
                state = "mute"

        rows.append({
            "index": entry.index,
            "split": entry.split,
            "params": dict(entry.params),
            "path": entry.y_path,
            "state": state,
            "native_status": entry.status,
            "classification": classification,
            "synthetic": entry.synthetic_mute,
            "file_exists": exists,
        })

    return rows


def summarize(workspace):
    """Report planned capture progress, not full parameter-grid coverage."""
    rows = capture_rows(workspace)
    planned = [
        row for row in rows
        if row["split"] in ("train", "validation")
    ]

    counts = Counter(row["state"] for row in planned)

    eligible = [
        row for row in planned
        if row["classification"] != "avoid"
    ]

    completed = sum(
        row["state"] == "captured"
        and row["file_exists"] is True
        or row["state"] == "mute"
        and row["synthetic"]
        and row["native_status"] == "captured"
        for row in eligible
    )

    return {
        "total": len(planned),
        "eligible": len(eligible),
        "completed": completed,
        "pending": counts["pending"],
        "captured": counts["captured"],
        "missing_files": counts["missing_file"],
        "unavailable": counts["unavailable"],
        "excluded": counts["excluded"],
        "skipped": counts["skipped"],
        "errors": counts["error"],
        "mute": counts["mute"],
        "progress_percent": (
            100.0 * completed / len(eligible)
            if eligible else None
        ),
        "states": dict(counts),
    }
