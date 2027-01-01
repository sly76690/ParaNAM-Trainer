"""Immutable studio references for reusable rig setups."""

from copy import deepcopy
import re

from .sly_studio_store import studio_digest
from .sly_studio import validate_studio
from .sly_signal_chain import validate_chain


def validate_studio_reference(reference):

    if not isinstance(reference, dict):
        raise ValueError("Invalid studio reference")

    if set(reference) != {
        "studio_id", "revision", "sha256"
    }:
        raise ValueError("Invalid studio reference fields")

    if not isinstance(reference["studio_id"], str):
        raise ValueError("Invalid studio identity")

    if not re.fullmatch(
        r"[0-9a-f]{32}", reference["studio_id"]
    ):
        raise ValueError("Invalid studio identity")

    revision = reference["revision"]

    if type(revision) is not int or not (
        1 <= revision <= 999999
    ):
        raise ValueError("Invalid studio revision")

    digest = reference["sha256"]

    if not isinstance(digest, str) or not re.fullmatch(
        r"[0-9a-f]{64}", digest
    ):
        raise ValueError("Invalid studio digest")

    return reference


def studio_reference(studio):

    validate_studio(studio)

    return validate_studio_reference({
        "studio_id": studio["studio_id"],
        "revision": studio["revision"],
        "sha256": studio_digest(studio),
    })


def validate_studio_chain(studio, chain):

    validate_studio(studio)
    validate_chain(chain)

    stages = chain["stages"]

    source = next(
        (s for s in stages if s["role"] == "source"),
        None,
    )

    recording = next(
        (s for s in stages if s["role"] == "recording"),
        None,
    )

    if source is None or recording is None:
        raise ValueError(
            "Studio association requires both audio endpoints"
        )

    reference = studio["device_ref"]
    mapping = studio["mapping"]

    if (
        source["device_ref"] != reference
        or recording["device_ref"] != reference
    ):
        raise ValueError(
            "Rig audio endpoints differ from associated studio"
        )

    if (
        source["output_port_id"] != mapping["output_port_id"]
        or recording["input_port_id"] != mapping["input_port_id"]
    ):
        raise ValueError(
            "Rig physical ports differ from associated studio"
        )

    return True


def resolve_rig_studio(setup, store):

    reference = setup.get("studio_ref")

    if reference is None:
        return None

    validate_studio_reference(reference)

    studio = store.load(
        reference["studio_id"],
        reference["revision"],
    )

    if studio_reference(studio) != reference:
        raise ValueError("Studio reference integrity mismatch")

    chain = setup.get("structured_signal_chain")

    if chain is None:
        raise ValueError(
            "Studio association requires a structured signal chain"
        )

    validate_studio_chain(studio, chain)

    return studio


def attach_rig_studio(setup, studio, store):

    result = deepcopy(setup)

    result["studio_ref"] = studio_reference(studio)

    resolve_rig_studio(result, store)

    return result
