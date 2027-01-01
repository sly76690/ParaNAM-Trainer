"""Read-only historical rig context recovery."""

import hashlib
import json
import re
from pathlib import Path

from .rig_parameter_aliases import canonical_name


def sha256_file(path):

    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def read_metadata(directory):

    path = Path(directory) / "capture_project.json"

    return json.loads(path.read_text(encoding="utf-8"))


def source_candidates(data, search_roots):

    provenance = (
        data.get("user_metadata", {})
        .get("virtual_reamp") or {}
    )

    source = provenance.get("source")

    if not source:
        return []

    original = Path(source)
    candidates = [original]

    for root in search_roots:

        root = Path(root)

        candidates.extend([
            root / original.name,
            root / "Projects" / original.name,
        ])

    result = []
    seen = set()

    for candidate in candidates:

        if not (candidate / "capture_project.json").is_file():
            continue

        resolved = candidate.resolve()

        if resolved not in seen:
            seen.add(resolved)
            result.append(resolved)

    return result


def verify_source(directory, provenance):

    directory = Path(directory).resolve()

    files = provenance.get("source_files", {})

    expected = files.get("capture_project.json")

    actual = sha256_file(
        directory / "capture_project.json"
    )

    metadata_match = bool(
        expected and actual == expected
    )

    matched = []
    missing = []
    mismatched = []

    for relative, expected_hash in files.items():

        if not relative.startswith("captures/"):
            continue

        path = (directory / relative).resolve()

        if not path.is_relative_to(directory):
            mismatched.append(relative)
            continue

        if not path.is_file():
            missing.append(relative)
            continue

        if sha256_file(path) == expected_hash:
            matched.append(relative)
        else:
            mismatched.append(relative)

    captures_match = bool(
        matched and not missing and not mismatched
    )

    return {
        "directory": str(directory),
        "metadata_match": metadata_match,
        "captures_match": captures_match,
        "matched": len(matched),
        "missing": missing,
        "mismatched": mismatched,
    }


def normalize_historical_notes(notes):

    notes = str(notes or "")

    notes = notes.replace(r"\r\n", "\n")
    notes = notes.replace(r"\n", "\n")
    notes = notes.replace(r"\r", "\n")
    notes = notes.replace(r"\t", "\t")

    notes = re.sub(
        r"\\u([0-9a-fA-F]{4})",
        lambda match: chr(int(match.group(1), 16)),
        notes,
    )

    return notes


def extract_fixed_proposals(notes, parameter_names):

    notes = normalize_historical_notes(notes)


    proposals = []

    for name in parameter_names:

        aliases = [name]

        if name == "Lead 1 Drive":
            aliases.extend(["Lead 1", "Lead1"])

        if name == "Lead 2 Drive":
            aliases.extend(["Lead 2", "Lead2"])

        pattern = "|".join(
            re.escape(alias)
            for alias in aliases
        )

        expression = (
            r"(?<![\w])"
            r"(?:" + pattern + r")"
            r"[ \t]*[:=]?[ \t]*"
            r"(-?\d+(?:[.,]\d+)?)"
            r"(?!\d|[.,]\d)"
            r"[ \t]*"
            r"(?=$|[\r\n,;])"
        )

        matches = []

        for match in re.finditer(
            expression,
            notes,
            flags=re.IGNORECASE,
        ):

            value = float(
                match.group(1).replace(",", ".")
            )

            matches.append({
                "value": value,
                "evidence": match.group(0),
            })

        values = {
            match["value"]
            for match in matches
        }

        if len(values) != 1:
            continue

        proposals.append({
            "parameter": name,
            "value": matches[0]["value"],
            "evidence": matches[0]["evidence"],
            "confirmed": False,
        })

    return proposals


def recover_historical_context(
    directory,
    parameter_names,
    search_roots=(),
    template_id="generic",
):

    data = read_metadata(directory)

    provenance = (
        data.get("user_metadata", {})
        .get("virtual_reamp") or {}
    )

    source = Path(directory)

    verification = None
    candidates = []

    if provenance:

        for candidate in source_candidates(
            data, search_roots
        ):

            report = verify_source(
                candidate, provenance
            )

            candidates.append(report)

        verified = [
            report for report in candidates
            if report["captures_match"]
        ]

        if not verified:
            return {
                "status": "source_unverified",
                "candidates": candidates,
                "proposals": [],
            }

        exact = [
            report for report in verified
            if report["metadata_match"]
        ]

        choices = exact or verified

        if len(choices) > 1:

            # Multiple exact matches represent equivalent
            # copies of the original source.
            if not all(
                item["metadata_match"]
                and item["captures_match"]
                for item in choices
            ):
                return {
                    "status": "ambiguous_source",
                    "candidates": candidates,
                    "proposals": [],
                }

            preferred_roots = [
                Path(root).resolve()
                for root in search_roots
            ]

            def priority(item):

                path = Path(item["directory"])

                for index, root in enumerate(
                    preferred_roots
                ):
                    if path.is_relative_to(root):
                        return (index, str(path))

                return (
                    len(preferred_roots),
                    str(path),
                )

            choices = sorted(choices, key=priority)

        verification = dict(choices[0])

        verification["equivalent_sources"] = [
            item["directory"] for item in choices
        ]

        source = Path(verification["directory"])

    source_data = read_metadata(source)

    notes = (
        source_data.get("user_metadata", {})
        .get("notes") or ""
    )

    variables = {
        canonical_name(template_id, control["name"])
        for project in (source_data, data)
        for control in project.get("knobs", [])
    }

    eligible = [
        name for name in parameter_names
        if canonical_name(template_id, name)
        not in variables
    ]

    proposals = extract_fixed_proposals(
        notes, eligible
    )

    return {
        "status": "review_required",
        "source": str(source),
        "verification": verification,
        "candidates": candidates,
        "notes": notes,
        "proposals": proposals,
    }
