"""Build the SLY macOS PKG without installing, GUI startup, audio or training."""

from pathlib import Path
import argparse
import hashlib
import json
import os
import platform
import plistlib
import runpy
import shutil
import subprocess
import sys
import time
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    subprocess.run([str(arg) for arg in args], cwd=ROOT, check=True, **kwargs)


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            value.update(chunk)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-directory", type=Path, default=ROOT / "installers")
    args = parser.parse_args()
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise RuntimeError("Build this installer natively on macOS Apple Silicon")
    for tool in ("pkgbuild", "productbuild", "codesign"):
        if not shutil.which(tool):
            raise RuntimeError("Missing build tool: " + tool)
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    version = runpy.run_path(str(ROOT / "paranam/__init__.py"))["__version__"]
    release = version.replace("+", "-").replace("sly", "SLY")
    build = ROOT / "build" / ("sly-pkg-" + revision[:8] + "-" + str(time.time_ns()))
    build.mkdir(parents=True)
    manifest = dict(
        application="ParaNAM Trainer SLY",
        version=version,
        revision=revision,
        architecture="arm64",
        distribution="local unsigned PKG",
        no_training_during_build=True,
        no_audio_during_build=True,
    )
    manifest_path = build / "sly-build.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    from PIL import Image

    image = Image.open(ROOT / "paranam/assets/TTSLogo.png").convert("RGBA")
    image.save(ROOT / "packaging/icon.icns")
    native = ROOT / "paranam/native/libparanam_playback.dylib"
    if not native.is_file():
        raise RuntimeError(
            "Build native/playback first; this PKG path does not fetch or modify submodules"
        )
    env = dict(
        os.environ,
        PARANAM_SLY_BUILD="1",
        PARANAM_SLY_MANIFEST=str(manifest_path),
        PARANAM_SLY_REVISION=revision,
        PYTHONPATH=str(ROOT),
        MPLCONFIGDIR=str(build / "mpl"),
        NUMBA_CACHE_DIR=str(build / "numba"),
    )
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        build / "dist",
        "--workpath",
        build / "freeze",
        ROOT / "packaging/ParaNAM.spec",
        env=env,
    )
    app = build / "dist" / "ParaNAM Trainer SLY.app"
    executable = app / "Contents/MacOS/ParaNAM Trainer SLY"
    if not executable.is_file():
        raise RuntimeError("Frozen SLY executable missing")
    # The freezer ad-hoc signs its Mach-O files; verify without requiring a Developer ID.
    run("codesign", "--verify", "--deep", "--strict", app)
    report = build / "bundle-check.json"
    probe_env = {
        key: value
        for key, value in os.environ.items()
        if key
        not in (
            "PYTHONPATH",
            "PYTHONHOME",
            "CONDA_PREFIX",
            "CONDA_DEFAULT_ENV",
            "VIRTUAL_ENV",
            "DYLD_LIBRARY_PATH",
            "DYLD_FRAMEWORK_PATH",
        )
    }
    probe_env.update(
        PARANAM_DISABLE_UPDATE_CHECK="1",
        MPLCONFIGDIR=str(build / "check-mpl"),
        NUMBA_CACHE_DIR=str(build / "check-numba"),
        XDG_CACHE_HOME=str(build / "cache"),
    )
    run(executable, "--bundle-check", report, env=probe_env, timeout=240)
    checked = json.loads(report.read_text())
    if not checked.get("ok") or checked["manifest"]["revision"] != revision:
        raise RuntimeError("Frozen offline bundle check failed: " + json.dumps(checked))
    with (app / "Contents/Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    if (
        info["CFBundleIdentifier"] != "com.sly.paranamtrainer"
        or info["ParaNAMSLYRevision"] != revision
    ):
        raise RuntimeError("Wrong installer application identity")
    # Derive minimum macOS from the frozen Mach-O objects instead of guessing Qt requirements.
    from macholib.MachO import MachO
    from macholib.mach_o import LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX

    minimum = (12, 0, 0)
    seen = set()
    for path in app.rglob("*"):
        if not path.is_file() or path.resolve() in seen:
            continue
        seen.add(path.resolve())
        with path.open("rb") as stream:
            magic = stream.read(4)
        if magic not in (
            b"\xcf\xfa\xed\xfe",
            b"\xce\xfa\xed\xfe",
            b"\xca\xfe\xba\xbe",
            b"\xbe\xba\xfe\xca",
        ):
            continue
        for header in MachO(str(path)).headers:
            for command, payload, _ in header.commands:
                if command.cmd in (LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX):
                    value = (
                        payload.minos
                        if command.cmd == LC_BUILD_VERSION
                        else payload.version
                    )
                    minimum = max(
                        minimum, (value >> 16, (value >> 8) & 255, value & 255)
                    )
    minimum_text = ".".join(str(x) for x in minimum)
    payload_root = build / "payload"
    payload_root.mkdir()
    shutil.copytree(app, payload_root / app.name, symlinks=True)
    component = build / "ParaNAM-SLY-component.pkg"
    components = build / "components.plist"
    run("pkgbuild", "--analyze", "--root", payload_root, components)
    with components.open("rb") as stream:
        items = plistlib.load(stream)
    for item in items:
        item["BundleIsRelocatable"] = False
        item["BundleIsVersionChecked"] = False
    with components.open("wb") as stream:
        plistlib.dump(items, stream)
    run(
        "pkgbuild",
        "--root",
        payload_root,
        "--component-plist",
        components,
        "--identifier",
        "com.sly.paranamtrainer.pkg",
        "--version",
        version.split("+")[0],
        "--install-location",
        "/Applications",
        component,
    )
    resources = build / "resources"
    resources.mkdir()
    welcome = resources / "welcome.html"
    welcome.write_text(
        "<html><body><h2>ParaNAM Trainer SLY</h2><p>"
        + escape(version)
        + " / "
        + revision[:8]
        + "</p><p>Installs /Applications/ParaNAM Trainer SLY.app. Does not start the app, training or audio, and does not move user projects.</p>"
        "<p>Default projects: ~/Downloads/PNAM. Local build, not Developer ID signed or notarized.</p></body></html>"
    )
    distribution = build / "Distribution.xml"
    distribution.write_text(
        '''<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
<title>ParaNAM Trainer SLY</title>
<options customize="never" require-scripts="false" hostArchitectures="arm64"/>
<domains enable_localSystem="true" enable_currentUserHome="false" enable_anywhere="false"/>
<volume-check><allowed-os-versions><os-version min="'''
        + minimum_text
        + '''"/></allowed-os-versions></volume-check>
<welcome file="welcome.html"/>
<choices-outline><line choice="default"/></choices-outline>
<choice id="default" visible="false"><pkg-ref id="com.sly.paranamtrainer.pkg"/></choice>
<pkg-ref id="com.sly.paranamtrainer.pkg" version="'''
        + version.split("+")[0]
        + """" onConclusion="none">ParaNAM-SLY-component.pkg</pkg-ref>
</installer-gui-script>"""
    )
    output = args.output_directory.resolve()
    output.mkdir(parents=True, exist_ok=True)
    pkg = output / f"ParaNAM-Trainer-SLY-{release}-{revision[:8]}-macOS-arm64.pkg"
    if pkg.exists():
        raise RuntimeError("Installer exists; refusing overwrite")
    run(
        "productbuild",
        "--distribution",
        distribution,
        "--resources",
        resources,
        "--package-path",
        build,
        pkg,
    )
    run(
        "pkgutil",
        "--payload-files",
        component,
        stdout=(build / "payload-files.txt").open("w"),
    )
    run("pkgutil", "--expand", pkg, build / "expanded-pkg")
    if not (build / "expanded-pkg" / "Distribution").is_file():
        raise RuntimeError("Invalid product archive")
    receipt = dict(
        manifest,
        package=str(pkg),
        sha256=digest(pkg),
        bytes=pkg.stat().st_size,
        build_directory=str(build),
        minimum_macos=minimum_text,
        bundle_check=checked,
        install_location="/Applications/ParaNAM Trainer SLY.app",
        signed=False,
        notarized=False,
    )
    pkg.with_suffix(".pkg.sha256").write_text(
        receipt["sha256"] + "  " + pkg.name + "\n"
    )
    pkg.with_suffix(".build.json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2), flush=True)


if __name__ == "__main__":
    main()
