"""Read-only integrity gateway for progressive capture reuse."""

from dataclasses import dataclass, field
from copy import deepcopy
from pathlib import Path
import re

from .sly_library import sha256
from nam.capture.project import CaptureEntryModel


@dataclass
class IntegrityResult:

    identity: str
    status: str
    blockers: list = field(default_factory=list)
    recording_path: str | None = None
    recording_sha256: str | None = None
    project_id: str | None = None
    original_entry: dict | None = None


def verify_library_capture(
    library,
    identity,
    expected_entry=None,
):
    """Verify catalogue identity and original recording bytes."""

    result = IntegrityResult(
        identity=identity,
        status="incompatible",
    )

    try:

        before = library.read_bytes()
        data = library.decode(before)

        capture = data["captures"][identity]

        project_id = capture["project"]
        project = data["projects"][project_id]

        prefix, separator, offset = identity.rpartition(":")

        if (
            not separator
            or prefix != project_id
            or not offset.isdecimal()
        ):

            raise ValueError(
                "Invalid capture identity"
            )

        original = capture["original_entry"]

        entries = project["metadata"]["entries"]

        if int(offset) >= len(entries):

            raise ValueError(
                "Capture offset outside project snapshot"
            )

        if entries[int(offset)] != original:

            raise ValueError(
                "Capture metadata differs from project snapshot"
            )

        if original.get("status") != "captured":

            raise ValueError(
                "Original entry is not captured"
            )

        entry = CaptureEntryModel.model_validate(original)

        if expected_entry is not None:

            expected = expected_entry.model_dump(
                mode="json"
            )

            actual = entry.model_dump(mode="json")

            if expected != actual:

                raise ValueError(
                    "Capture identity does not match expected entry"
                )

        fingerprint = capture["asset"]

        if not re.fullmatch(
            r"[0-9a-f]{64}", fingerprint
        ):

            raise ValueError(
                "Invalid recording SHA-256"
            )

        path = Path(library.resolve(identity))

        if sha256(path) != fingerprint:

            raise ValueError(
                "Recording integrity verification failed"
            )

        if library.read_bytes() != before:

            raise ValueError(
                "Catalogue changed during verification"
            )

        result.project_id = project_id
        result.recording_path = str(path)
        result.recording_sha256 = fingerprint
        result.original_entry = deepcopy(original)

        # Only the output recording has been verified.
        result.status = "output_verified"

    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:

        result.blockers.append(str(exc))

    return result
