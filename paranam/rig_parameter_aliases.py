"""Explicit hardware-specific parameter aliases."""

import re


ALIASES = {
    "mesa_triaxis": {
        "Gain": ("Gain",),
        "Treble": ("Treble",),
        "Middle": ("Middle", "Mid"),
        "Bass": ("Bass",),
        "Lead 1 Drive": (
            "Lead 1 Drive", "Lead 1", "Lead1",
        ),
        "Lead 2 Drive": (
            "Lead 2 Drive", "Lead 2", "Lead2",
        ),
        "Master": ("Master",),
        "Presence": ("Presence",),
        "Dynamic Voice": (
            "Dynamic Voice", "DynamicVoice",
        ),
    },
}


def normalize_name(name):

    return re.sub(
        r"[\s_-]+", "", name
    ).casefold()


def canonical_name(template_id, name):

    aliases = ALIASES.get(template_id, {})

    normalized = normalize_name(name)

    for canonical, names in aliases.items():

        if normalized in {
            normalize_name(item)
            for item in names
        }:

            return canonical

    return name


def resolve_template_controls(
    template_id,
    template_controls,
    project_controls,
):

    occupied = {}

    for name in project_controls:

        canonical = canonical_name(
            template_id, name
        )

        if canonical in occupied:

            raise ValueError(
                "Ambiguous project controls: "
                f"{occupied[canonical]} and {name}"
            )

        occupied[canonical] = name

    unknown = []

    for name in template_controls:

        canonical = canonical_name(
            template_id, name
        )

        if canonical not in occupied:
            unknown.append(name)

    return {
        "variables": list(project_controls),
        "unknown": unknown,
        "mapping": occupied,
    }
