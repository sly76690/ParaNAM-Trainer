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
            "virtual": "virtual_reamp" in entry.user_metadata,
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


def parameter_axes(workspace):
    """Return the native neural capture axes."""
    from nam.capture.params import SwitchSpec
    from nam.capture.planner import _capture_grid_values

    axes = {}

    for control in workspace.project.control_specs():
        if isinstance(control, SwitchSpec):
            values = control.enum_names
        elif control.clean_volume:
            values = (control.max,)
        else:
            values = _capture_grid_values(
                control.to_param_spec(), control.step
            )

        axes[control.name] = tuple(values)

    return axes


def parameter_coverage(workspace, fixed=None):
    """Measure unique recorded settings on the native capture grid."""
    from math import prod
    from nam.capture.plan_rules import allowed_grid_size, allows
    from .capture_manager import key

    fixed = dict(fixed or {})
    axes = parameter_axes(workspace)

    for name, value in fixed.items():
        if name not in axes or value not in axes[name]:
            raise ValueError(f"Unknown axis or value: {name}={value}")

    selected = {
        name: (fixed[name],) if name in fixed else values
        for name, values in axes.items()
    }

    rules = tuple(
        rule for rule in workspace.project.plan_rules
        if rule.kind == "avoid"
    )

    total = prod(len(values) for values in selected.values())

    allowed = (
        allowed_grid_size(tuple(selected.items()), rules)
        if rules else total
    )

    captured = set()
    train = set()
    validation = set()
    synthetic = set()
    off_grid = set()

    for row in capture_rows(workspace):
        if row["split"] not in ("train", "validation"):
            continue

        params = dict(key(row["params"]))

        if any(params.get(n) != v for n, v in fixed.items()):
            continue

        if row["classification"] == "avoid":
            continue

        physical = (
            row["state"] == "captured"
            and row["file_exists"] is True
        )

        mute = (
            row["state"] == "mute"
            and row["synthetic"]
            and row["native_status"] == "captured"
        )

        if not physical and not mute:
            continue

        setting = key(params)

        if (
            set(params) != set(axes)
            or any(
                params[n] not in values
                for n, values in selected.items()
            )
        ):
            off_grid.add(setting)
            continue

        if not allows(rules, params):
            continue

        if mute:
            synthetic.add(setting)
        else:
            captured.add(setting)
            if row["split"] == "train":
                train.add(setting)
            else:
                validation.add(setting)

    covered = captured | synthetic

    return {
        "axes": selected,
        "total": total,
        "allowed": allowed,
        "forbidden": total - allowed,
        "captured": len(captured),
        "train": len(train),
        "validation": len(validation),
        "synthetic": len(synthetic),
        "covered": len(covered),
        "off_grid": len(off_grid),
        "missing": allowed - len(covered),
        "coverage_percent": (
            100.0 * len(covered) / allowed
            if allowed else None
        ),
    }
