"""Equipment-driven operating mode definitions."""

from copy import deepcopy


TRIAXIS_MODES = [
    {
        "id": f"{group} {color}",
        "group": group,
        "label": color,
        "color": hex_color,
        "verification": "documented",
    }
    for group, colors in (
        ("Rhythm", (
            ("Green", "#70B980"),
            ("Yellow", "#DBC66D"),
        )),
        ("Lead 1", (
            ("Green", "#70B980"),
            ("Yellow", "#DBC66D"),
            ("Red", "#D87979"),
        )),
        ("Lead 2", (
            ("Green", "#70B980"),
            ("Yellow", "#DBC66D"),
            ("Red", "#D87979"),
        )),
    )
    for color, hex_color in colors
]


# Transitional catalogue for existing hardware profiles.
# Explicit profile definitions always take precedence.

DOCUMENTED_MODES = {
    "mesa-boogie-triaxis-v1": TRIAXIS_MODES,
}


def operating_modes(profile):

    if "operating_modes" in profile:
        return deepcopy(profile["operating_modes"])

    return deepcopy(
        DOCUMENTED_MODES.get(
            profile["profile_id"],
            [],
        )
    )
