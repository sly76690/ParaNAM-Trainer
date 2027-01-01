"""Network storage recovery without weakening storage guards."""

import os
import re
import sys
import time
import subprocess

from pathlib import Path
from dataclasses import dataclass
from threading import Lock
from urllib.parse import urlsplit, unquote


_connection_lock = Lock()


@dataclass(frozen=True)
class ConnectionResult:

    status: str
    message: str

    @property
    def connected(self):
        return self.status == "connected"


def validate_network_url(url):

    if not isinstance(url, str):
        raise ValueError("Invalid network address.")

    if any(ord(char) < 33 for char in url):
        raise ValueError("Invalid characters in network address.")

    parsed = urlsplit(url)

    if parsed.scheme != "smb" or not parsed.hostname:
        raise ValueError("Enter a valid SMB network address.")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Credentials must be managed by the system.")

    if parsed.query or parsed.fragment or parsed.port is not None:
        raise ValueError("Unsupported SMB address.")

    share = unquote(parsed.path.strip("/"))

    if (
        not share
        or share in (".", "..")
        or "/" in share
        or "\\\\" in share
        or any(ord(char) < 32 for char in share)
    ):
        raise ValueError("Enter one SMB share.")

    return parsed.hostname.casefold(), share.casefold()


def validate_network_profile(profile):

    identity = validate_network_url(profile.network_url)

    if profile.kind not in ("Network", "Hybrid"):
        raise ValueError("SMB recovery requires a network profile.")

    if type(profile.auto_reconnect) is not bool:
        raise ValueError("Invalid reconnection preference.")

    if (
        type(profile.reconnect_timeout) is not int
        or not 5 <= profile.reconnect_timeout <= 300
    ):
        raise ValueError("Connection timeout must be 5 to 300 seconds.")

    if len(profile.mounts) != 1:
        raise ValueError("Recovery currently requires one network mount.")

    mount = Path(profile.mounts[0])

    if not mount.is_absolute() or ".." in mount.parts:
        raise ValueError("Invalid mount point.")

    return identity, mount


def mounted_share(mount):

    result = subprocess.run(
        ["/sbin/mount", "-t", "smbfs"],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )

    for line in result.stdout.splitlines():

        match = re.match(
            r"^//(.+) on (.+) " + re.escape("(smbfs") + "(?:,|[)])",
            line,
        )

        if not match:
            continue

        source, destination = match.groups()

        if Path(destination) != mount:
            continue

        parsed = urlsplit("smb://" + source)

        if parsed.hostname:
            return (
                parsed.hostname.casefold(),
                unquote(parsed.path.strip("/")).casefold(),
            )

    return None


def verify_storage(profile):

    identity, mount = validate_network_profile(profile)

    if sys.platform != "darwin":
        return ConnectionResult(
            "unsupported",
            "Automatic SMB recovery is not available on this platform.",
        )

    if not mount.is_mount():
        return ConnectionResult(
            "offline",
            "Network storage is not mounted.",
        )

    if mounted_share(mount) != identity:
        return ConnectionResult(
            "identity_mismatch",
            "The mounted volume is not the expected SMB share.",
        )

    for role in ("root", "library"):

        path = profile.path(role)

        if not path.resolve().is_relative_to(mount.resolve()):
            return ConnectionResult(
                "identity_mismatch",
                "The configured directory is outside the expected mount.",
            )

        if not path.is_dir() or not os.access(path, os.R_OK):
            return ConnectionResult(
                "unavailable",
                "Expected storage directory is unavailable.",
            )

        if not os.access(path, os.W_OK):
            return ConnectionResult(
                "read_only",
                "Network storage is read-only.",
            )

    return ConnectionResult(
        "connected",
        "Expected network storage is available.",
    )


def request_native_mount(profile, cancel, deadline):

    if getattr(sys, "frozen", False):
        raise OSError(
            "Native network recovery is not yet configured "
            "for packaged applications."
        )

    command = [
        sys.executable,
        "-m",
        "paranam.storage_netfs",
        profile.network_url,
    ]

    process = subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:

        while True:

            if cancel():
                return False

            remaining = deadline - time.monotonic()

            if remaining <= 0:
                raise subprocess.TimeoutExpired(
                    command, profile.reconnect_timeout
                )

            try:

                _, stderr = process.communicate(
                    timeout=min(0.25, remaining)
                )

            except subprocess.TimeoutExpired:
                continue

            if process.returncode != 0:

                raise OSError(
                    stderr.strip()
                    or "Native SMB connection failed."
                )

            return True

    finally:

        if process.poll() is None:

            process.kill()
            process.communicate()


def reconnect(profile, *, cancel=None, progress=None, force=False):

    cancel = cancel or (lambda: False)
    progress = progress or (lambda state: None)

    if not _connection_lock.acquire(blocking=False):
        return ConnectionResult(
            "busy",
            "Another connection attempt is already running.",
        )

    try:

        if cancel():
            return ConnectionResult("cancelled", "Connection cancelled.")

        if not profile.network_url:
            return ConnectionResult(
                "not_configured",
                "No network address configured.",
            )

        validate_network_profile(profile)

        progress("verifying")
        result = verify_storage(profile)

        if result.status != "offline":
            return result

        if not force and not profile.auto_reconnect:
            return result

        if cancel():
            return ConnectionResult("cancelled", "Connection cancelled.")

        progress("connecting")

        deadline = time.monotonic() + profile.reconnect_timeout

        try:

            completed = request_native_mount(
                profile, cancel, deadline
            )

        except subprocess.TimeoutExpired:

            return ConnectionResult(
                "timeout",
                "Native network connection timed out.",
            )

        if not completed:

            return ConnectionResult(
                "cancelled",
                "Connection wait cancelled.",
            )

        while time.monotonic() < deadline:

            if cancel():
                return ConnectionResult(
                    "cancelled",
                    "Connection wait cancelled.",
                )

            result = verify_storage(profile)

            if result.status != "offline":
                return result

            time.sleep(0.5)

        return ConnectionResult(
            "timeout",
            "Network connection was not established in time.",
        )

    except (
        OSError,
        ValueError,
        subprocess.SubprocessError,
    ) as exc:

        return ConnectionResult("error", str(exc))

    finally:

        _connection_lock.release()
