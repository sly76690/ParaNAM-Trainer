"""Generic hardware templates for SLY Rig Context."""

from copy import deepcopy

from .rig_context import RigContext
from .rig_parameter_aliases import (
    resolve_template_controls,
)


BUILTIN_TEMPLATES = {
    "generic": {
        "name": "Generic hardware",
        "hardware": [],
        "controls": [],
    },
    "mesa_triaxis": {
        "name": "Mesa Boogie TriAxis",
        "hardware": [{
            "make": "Mesa Boogie",
            "model": "TriAxis",
            "type": "preamp",
            "serial": "",
            "firmware": "",
            "mode": "",
        }],
        "controls": [
            "Gain",
            "Treble",
            "Middle",
            "Bass",
            "Lead 1 Drive",
            "Lead 2 Drive",
            "Master",
            "Presence",
            "Dynamic Voice",
        ],
        "mode_choices": [
            "Rhythm Green",
            "Rhythm Yellow",
            "Lead 1 Green",
            "Lead 1 Yellow",
            "Lead 1 Red",
            "Lead 2 Green",
            "Lead 2 Yellow",
            "Lead 2 Red",
        ],
    },
}


def list_templates():

    return [
        (identity, template["name"])
        for identity, template in BUILTIN_TEMPLATES.items()
    ]


def get_template(identity):

    if identity not in BUILTIN_TEMPLATES:
        raise ValueError(f"Unknown rig template: {identity}")

    return deepcopy(BUILTIN_TEMPLATES[identity])


def create_from_template(identity, variable_controls=()):

    template = get_template(identity)
    resolution = resolve_template_controls(
        identity,
        template["controls"],
        list(variable_controls),
    )

    return RigContext(
        name=template["name"],
        hardware=template["hardware"],
        variable_settings=resolution["variables"],
        unknown_settings=resolution["unknown"],
    ).validate()


def parameter_rows(context):

    return [
        *[
            (name, "Variable", None)
            for name in context.variable_settings
        ],
        *[
            (name, "Fixed", value)
            for name, value in context.fixed_settings.items()
        ],
        *[
            (name, "Unknown", None)
            for name in context.unknown_settings
        ],
    ]


def classify_parameters(rows):

    fixed = {}
    variable = []
    unknown = []
    seen = set()

    for name, classification, value in rows:

        name = name.strip()

        if not name:
            raise ValueError("Parameter name is required")

        if name in seen:
            raise ValueError(f"Duplicate parameter: {name}")

        seen.add(name)

        if classification == "Fixed":

            if value is None or value == "":
                raise ValueError(
                    f"Missing fixed value: {name}"
                )

            fixed[name] = value

        elif classification == "Variable":
            variable.append(name)

        elif classification == "Unknown":
            unknown.append(name)

        else:
            raise ValueError(
                f"Invalid classification: {classification}"
            )

    return {
        "fixed_settings": fixed,
        "variable_settings": variable,
        "unknown_settings": unknown,
    }
