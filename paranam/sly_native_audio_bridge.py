"""SLY — read-only bridge to native audio preferences."""

import json
from copy import deepcopy
from math import isfinite


ROUTING_FIELDS = (
    "input_channel",
    "output_channel",
    "loopback_input_channel",
    "loopback_output_channel",
    "instrument_input_channel",
    "monitor_output_left",
    "monitor_output_right",
    "loopback_enabled",
    "blocksize",
    "playback_blocksize",
    "sample_rate",
)


CALIBRATION_FIELDS = (
    "input_level_dbu",
    "output_level_dbu",
    "capture_level_dbfs",
    "instrument_level_dbu",
    "calibration_frequency",
)


def numeric_value(value):

    if type(value) not in (int, float):
        return None

    if not isfinite(value):
        return None

    return value


def extract_audio_environment(setup, *, routes=None, identity=None):

    """Extract remembered settings without claiming live verification."""

    if setup is None:
        setup = {}

    if not isinstance(setup, dict):
        raise ValueError("Invalid native audio configuration")

    audio = setup.get("audio")

    if audio is None:
        audio = {}

    if not isinstance(audio, dict):
        raise ValueError("Invalid native audio settings")

    if routes is None:
        routes = {}

    if not isinstance(routes, dict):
        raise ValueError("Invalid remembered device routes")

    if identity is not None:

        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("Invalid audio device identity")

    remembered = routes.get(identity, {}) if identity else {}

    if not isinstance(remembered, dict):
        raise ValueError("Invalid device routing configuration")

    routing = {}
    provenance = {}
    conflicts = []

    for field in ROUTING_FIELDS:

        native_value = audio.get(field)

        if native_value is None:
            native_value = setup.get(field)

        remembered_value = remembered.get(field)

        if native_value is not None:

            routing[field] = deepcopy(native_value)
            provenance[field] = "native_setup"

            if (
                remembered_value is not None
                and remembered_value != native_value
            ):

                conflicts.append({
                    "field": field,
                    "native": deepcopy(native_value),
                    "remembered": deepcopy(remembered_value),
                })

        elif remembered_value is not None:

            routing[field] = deepcopy(remembered_value)
            provenance[field] = "remembered_device_route"

        else:

            routing[field] = None
            provenance[field] = "undocumented"

    calibration = {
        field: numeric_value(setup.get(field))
        for field in CALIBRATION_FIELDS
    }

    return {
        "schema_version": 1,
        "audio_identity": identity,
        "native_audio": deepcopy(audio),
        "routing": routing,
        "routing_provenance": provenance,
        "routing_conflicts": conflicts,
        "remembered_calibration": calibration,
        "physical_mapping_confirmed": False,
        "device_identity_confirmed": False,
        "live_device_verified": False,
        "calibration_verified": False,
        "acquisition_ready": False,
    }


def documentation_gaps(environment):

    gaps = []

    if not environment.get("audio_identity"):
        gaps.append("Audio device identity not documented")

    routing = environment["routing"]

    for field in (
        "input_channel",
        "output_channel",
        "sample_rate",
    ):

        if routing.get(field) is None:
            gaps.append(f"Missing native audio setting: {field}")

    if environment["routing_conflicts"]:
        gaps.append("Remembered audio routes require review")

    if not environment["device_identity_confirmed"]:
        gaps.append("Audio device identity requires confirmation")

    if not environment["physical_mapping_confirmed"]:
        gaps.append("Physical port mapping requires confirmation")

    if not environment["calibration_verified"]:
        gaps.append("Calibration requires verification")

    return gaps


def native_audio_identity(setup):

    """Resolve the remembered identity using native trainer semantics."""

    if not isinstance(setup, dict):
        return None

    audio = setup.get("audio")

    if not isinstance(audio, dict):
        return None

    host_api = audio.get("host_api")
    input_device = audio.get("input_device")
    output_device = audio.get("output_device")

    if not all(
        isinstance(value, str) and value.strip()
        for value in (host_api, input_device)
    ):
        return None

    if output_device not in (None, "", input_device):
        return None

    return json.dumps(
        [host_api, input_device],
        ensure_ascii=False,
    )


def extract_remembered_environment(setup, routes=None):

    """Read remembered configuration without asserting physical identity."""

    identity = native_audio_identity(setup)

    return extract_audio_environment(
        setup,
        routes=routes,
        identity=identity,
    )
