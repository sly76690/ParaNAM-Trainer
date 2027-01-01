"""Resumable acquisition progress with explicit state transitions."""

from copy import deepcopy
from datetime import datetime, timezone

from .acquisition_session_store import fingerprint


TRANSITIONS = {
    "pending": {"recording", "skipped"},
    "recording": {"captured", "failed", "pending"},
    "captured": {"verified", "failed"},
    "verified": set(),
    "failed": {"pending", "recording", "skipped"},
    "skipped": {"pending"},
}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def initialize_progress(session):

    items = {}

    for split in ("train", "validation"):

        for coordinates in session["plan"][split]:

            identity = fingerprint({
                "session_id": session["session_id"],
                "split": split,
                "coordinates": coordinates,
            })

            if identity in items:
                raise ValueError(
                    "Duplicate acquisition identity"
                )

            items[identity] = {
                "identity": identity,
                "split": split,
                "coordinates": deepcopy(coordinates),
                "state": "pending",
                "attempts": 0,
                "history": [],
                "receipt": None,
            }

    return {
        "schema_version": 1,
        "session_id": session["session_id"],
        "session_fingerprint": fingerprint(session),
        "items": items,
    }


def transition(
    progress,
    identity,
    state,
    *,
    note=None,
    receipt=None,
):

    result = deepcopy(progress)
    item = result["items"][identity]

    previous = item["state"]

    if state not in TRANSITIONS[previous]:

        raise ValueError(
            f"Invalid transition: {previous} -> {state}"
        )

    if state in ("captured", "verified"):

        if not isinstance(receipt, dict) or not receipt:

            raise ValueError(
                "Acquisition receipt required"
            )

    if state in ("failed", "skipped"):

        if not isinstance(note, str) or not note.strip():

            raise ValueError(
                "A reason is required"
            )

    if state == "recording":

        item["attempts"] += 1
        item["receipt"] = None

    if receipt is not None:

        item["receipt"] = deepcopy(receipt)

    item["state"] = state

    item["history"].append({
        "from": previous,
        "to": state,
        "timestamp": timestamp(),
        "note": note,
        "receipt": deepcopy(receipt),
    })

    return result


def recover_interrupted(progress):

    result = deepcopy(progress)

    for identity, item in progress["items"].items():

        if item["state"] == "recording":

            result = transition(
                result,
                identity,
                "pending",
                note="Interrupted recording requires review",
            )

    return result


def summarize_progress(progress):

    counts = {
        state: 0
        for state in TRANSITIONS
    }

    for item in progress["items"].values():

        counts[item["state"]] += 1

    total = sum(counts.values())

    return {
        **counts,
        "total": total,
        "remaining": total - counts["verified"],
        "percent": (
            100 * counts["verified"] / total
            if total else 0.0
        ),
        "complete": total > 0 and (
            counts["verified"] == total
        ),
    }


def validate_session_binding(session, progress):

    if progress["session_id"] != session["session_id"]:

        raise ValueError(
            "Progress session identity mismatch"
        )

    if progress["session_fingerprint"] != fingerprint(session):

        raise ValueError(
            "Session fingerprint changed"
        )

    expected = initialize_progress(session)["items"]
    actual = progress["items"]

    if set(expected) != set(actual):

        raise ValueError(
            "Acquisition identities changed"
        )

    for identity, original in expected.items():

        current = actual[identity]

        for field in ("identity", "split", "coordinates"):

            if current[field] != original[field]:

                raise ValueError(
                    f"Acquisition {field} changed"
                )

        if current["state"] not in TRANSITIONS:

            raise ValueError(
                "Unknown acquisition state"
            )

    return True
