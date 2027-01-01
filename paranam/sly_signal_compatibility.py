"""SLY — nominal signal compatibility assessment."""

from .sly_signal_chain import (
    resolve_chain,
    documentation_gaps,
)


COMPATIBLE = "compatible"
REVIEW = "requires_review"
INCOMPATIBLE = "incompatible"


ANALOG_TYPES = {
    "instrument",
    "line",
    "microphone",
    "speaker",
}


KNOWN_TYPES = ANALOG_TYPES | {
    "digital_audio",
    "midi",
    "control",
}


def assessment(status, code, message):

    return {
        "status": status,
        "code": code,
        "message": message,
    }


def assess_connection(output_port, input_port):

    if output_port is None or input_port is None:

        return assessment(
            REVIEW,
            "missing_port",
            "Select both physical ports.",
        )

    if output_port["direction"] not in (
        "output", "bidirectional"
    ):

        return assessment(
            INCOMPATIBLE,
            "invalid_output_direction",
            "The source port is not an output.",
        )

    if input_port["direction"] not in (
        "input", "bidirectional"
    ):

        return assessment(
            INCOMPATIBLE,
            "invalid_input_direction",
            "The destination port is not an input.",
        )

    source = output_port["signal_type"].strip().lower()
    destination = input_port["signal_type"].strip().lower()

    if source == "speaker" and destination in {
        "line", "instrument", "microphone",
        "digital_audio", "midi", "control",
    }:

        return assessment(
            INCOMPATIBLE,
            "speaker_level_hazard",
            "Speaker-level output is incompatible with "
            "the declared destination input.",
        )

    if (
        source not in KNOWN_TYPES
        or destination not in KNOWN_TYPES
    ):

        return assessment(
            REVIEW,
            "unknown_signal_type",
            "Signal characteristics require documentation.",
        )

    if source == destination == "speaker":

        return assessment(
            REVIEW,
            "speaker_load_review",
            "Verify impedance, power handling and load requirements.",
        )

    if source not in ANALOG_TYPES or destination not in ANALOG_TYPES:

        if source != destination:

            return assessment(
                INCOMPATIBLE,
                "signal_domain_mismatch",
                "The declared signal domains do not match.",
            )

        return assessment(
            REVIEW,
            "protocol_review",
            "Verify protocol, format and routing compatibility.",
        )

    if destination == "speaker":

        return assessment(
            INCOMPATIBLE,
            "speaker_input_mismatch",
            "The source is not declared as a speaker-level output.",
        )

    if source != destination:

        return assessment(
            REVIEW,
            "analog_level_review",
            "Verify signal levels, impedance and conversion requirements.",
        )

    output_connector = output_port.get("connector", "").strip()
    input_connector = input_port.get("connector", "").strip()

    if (
        not output_connector
        or not input_connector
        or output_connector.lower() == "unknown"
        or input_connector.lower() == "unknown"
    ):

        return assessment(
            REVIEW,
            "connector_unknown",
            "Physical connector information is incomplete.",
        )

    if output_connector.casefold() != input_connector.casefold():

        return assessment(
            REVIEW,
            "connector_review",
            "Verify the required cable and connector wiring.",
        )

    return assessment(
        COMPATIBLE,
        "nominal_match",
        "Declared signal types and connectors match. "
        "Electrical characteristics are not independently verified.",
    )


def assess_chain(chain, store):

    resolved = resolve_chain(chain, store)

    gaps = documentation_gaps(chain)
    connections = []

    for source, destination in zip(
        resolved, resolved[1:]
    ):

        result = assess_connection(
            source["output_port"],
            destination["input_port"],
        )

        connections.append({
            "from_stage_id": source["stage"]["stage_id"],
            "to_stage_id": destination["stage"]["stage_id"],
            **result,
        })

    statuses = {
        connection["status"]
        for connection in connections
    }

    if INCOMPATIBLE in statuses:
        overall = INCOMPATIBLE

    elif gaps or REVIEW in statuses or not connections:
        overall = REVIEW

    else:
        overall = COMPATIBLE

    return {
        "status": overall,
        "connections": connections,
        "documentation_gaps": gaps,
        "electrically_verified": False,
        "acquisition_ready": False,
    }
