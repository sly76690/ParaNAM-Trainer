"""Offline regression tests for network storage recovery."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import subprocess

import pytest

from paranam.storage import Profile
from paranam import storage_network as network


def profile():

    return Profile(
        name="Test network",
        kind="Network",
        root="/Volumes/TestShare/Data",
        mounts=["/Volumes/TestShare"],
        network_url="smb://test.local/TestShare",
        auto_reconnect=True,
        reconnect_timeout=60,
    )


def test_legacy_defaults():

    legacy = Profile()

    assert legacy.network_url == ""
    assert legacy.auto_reconnect is False
    assert legacy.reconnect_timeout == 60


@pytest.mark.parametrize("url", [
    "https://server/share",
    "smb://user:password@server/share",
    "smb://user@server/share",
    "smb://server",
    "smb://server/share/subfolder",
    "smb://server/../",
    "smb://server/share?password=test",
    "smb://server:445/share",
    "smb://server/share#fragment",
])
def test_invalid_urls(url):

    with pytest.raises(ValueError):
        network.validate_network_url(url)


def test_valid_url():

    assert network.validate_network_url(
        "smb://test.local/TestShare"
    ) == ("test.local", "testshare")


@pytest.mark.parametrize("changes", [
    {"kind": "Local"},
    {"mounts": []},
    {"mounts": ["/Volumes/A", "/Volumes/B"]},
    {"mounts": ["relative/path"]},
    {"reconnect_timeout": 0},
    {"reconnect_timeout": 301},
    {"auto_reconnect": "yes"},
])
def test_invalid_profiles(changes):

    with pytest.raises(ValueError):
        network.validate_network_profile(
            replace(profile(), **changes)
        )


def test_mount_parser():

    output = (
        "//user@test.local/TestShare on "
        "/Volumes/TestShare (smbfs, nodev, nosuid)"
    )

    with patch.object(
        network.subprocess,
        "run",
        return_value=subprocess.CompletedProcess(
            [], 0, stdout=output, stderr=""
        ),
    ):

        assert network.mounted_share(
            Path("/Volumes/TestShare")
        ) == ("test.local", "testshare")

        assert network.mounted_share(
            Path("/Volumes/Other")
        ) is None


def test_wrong_mounted_share():

    with (
        patch.object(network.sys, "platform", "darwin"),
        patch.object(Path, "is_mount", return_value=True),
        patch.object(
            network,
            "mounted_share",
            return_value=("wrong.local", "testshare"),
        ),
    ):

        result = network.verify_storage(profile())

        assert result.status == "identity_mismatch"
        assert not result.connected


def test_offline_storage():

    with (
        patch.object(network.sys, "platform", "darwin"),
        patch.object(Path, "is_mount", return_value=False),
    ):

        assert network.verify_storage(
            profile()
        ).status == "offline"


def test_already_connected():

    with (
        patch.object(
            network,
            "verify_storage",
            return_value=network.ConnectionResult(
                "connected", "Available"
            ),
        ),
        patch.object(network.subprocess, "run") as command,
    ):

        assert network.reconnect(profile()).connected
        command.assert_not_called()


def test_recovery_disabled():

    with (
        patch.object(
            network,
            "verify_storage",
            return_value=network.ConnectionResult(
                "offline", "Unavailable"
            ),
        ),
        patch.object(network.subprocess, "run") as command,
    ):

        result = network.reconnect(
            replace(profile(), auto_reconnect=False)
        )

        assert result.status == "offline"
        command.assert_not_called()


def test_successful_reconnection():

    states = []

    with (
        patch.object(
            network,
            "verify_storage",
            side_effect=[
                network.ConnectionResult("offline", ""),
                network.ConnectionResult("offline", ""),
                network.ConnectionResult("connected", ""),
            ],
        ),
        patch.object(network, "request_native_mount", return_value=True) as command,
        patch.object(network.time, "sleep"),
    ):

        result = network.reconnect(
            profile(),
            progress=states.append,
        )

        assert result.connected
        assert states == ["verifying", "connecting"]

        command.assert_called_once()
        assert command.call_args.args[0] == profile()
        assert callable(command.call_args.args[1])


def test_reconnection_timeout():

    with (
        patch.object(
            network,
            "verify_storage",
            return_value=network.ConnectionResult(
                "offline", ""
            ),
        ),
        patch.object(network, "request_native_mount", return_value=True),
        patch.object(
            network.time,
            "monotonic",
            side_effect=[0, 61],
        ),
    ):

        assert network.reconnect(
            profile()
        ).status == "timeout"


def test_cancellation():

    with patch.object(
        network.subprocess, "run"
    ) as command:

        result = network.reconnect(
            profile(),
            cancel=lambda: True,
        )

        assert result.status == "cancelled"
        command.assert_not_called()


def test_no_network_address():

    assert network.reconnect(
        Profile()
    ).status == "not_configured"


def test_unsupported_platform():

    with (
        patch.object(network.sys, "platform", "linux"),
        patch.object(network.subprocess, "run") as command,
    ):

        assert network.reconnect(
            profile()
        ).status == "unsupported"

        command.assert_not_called()


def test_concurrent_recovery_prevented():

    assert network._connection_lock.acquire(
        blocking=False
    )

    try:

        assert network.reconnect(
            profile()
        ).status == "busy"

    finally:

        network._connection_lock.release()


def test_command_failure_releases_lock():

    with (
        patch.object(
            network,
            "verify_storage",
            return_value=network.ConnectionResult(
                "offline", ""
            ),
        ),
        patch.object(
            network,
            "request_native_mount",
            side_effect=OSError("Simulated failure"),
        ),
    ):

        assert network.reconnect(
            profile()
        ).status == "error"

    assert not network._connection_lock.locked()


def test_native_mount_command():

    from unittest.mock import MagicMock

    process = MagicMock()
    process.communicate.return_value = (None, "")
    process.returncode = 0
    process.poll.return_value = 0

    with patch.object(
        network.subprocess,
        "Popen",
        return_value=process,
    ) as launch:

        assert network.request_native_mount(
            profile(),
            lambda: False,
            network.time.monotonic() + 60,
        )

        assert launch.call_args.args[0] == [
            network.sys.executable,
            "-m",
            "paranam.storage_netfs",
            profile().network_url,
        ]

        process.kill.assert_not_called()


def test_native_mount_cancellation():

    from unittest.mock import MagicMock

    process = MagicMock()
    process.poll.return_value = None

    with patch.object(
        network.subprocess,
        "Popen",
        return_value=process,
    ):

        assert not network.request_native_mount(
            profile(),
            lambda: True,
            network.time.monotonic() + 60,
        )

        process.kill.assert_called_once()


def test_native_mount_error():

    from unittest.mock import MagicMock

    process = MagicMock()
    process.communicate.return_value = (
        None, "NetFS error"
    )
    process.returncode = 1
    process.poll.return_value = 1

    with patch.object(
        network.subprocess,
        "Popen",
        return_value=process,
    ):

        with pytest.raises(OSError, match="NetFS error"):

            network.request_native_mount(
                profile(),
                lambda: False,
                network.time.monotonic() + 60,
            )
