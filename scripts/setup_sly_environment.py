"""Create/check the canonical local venv without changing its base dependencies."""

from pathlib import Path
import argparse
import subprocess
import sys
import sysconfig
import venv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    environment = root / ".venv"
    if not args.check:
        if environment.exists():
            parser.error(".venv already exists; use --check (never overwritten)")
        if sys.version_info[:2] != (3, 12):
            parser.error(
                "Use the Python 3.12 runtime providing the existing application dependencies"
            )
        venv.EnvBuilder(system_site_packages=True, with_pip=False).create(environment)
        python = environment / "bin" / "python"
        purelib = subprocess.check_output(
            [
                str(python),
                "-c",
                "import sysconfig; print(sysconfig.get_path('purelib'))",
            ],
            text=True,
        ).strip()
        (Path(purelib) / "paranam_sly_source.pth").write_text(
            "import sys; sys.path.insert(0, " + repr(str(root)) + ")\n"
        )
        launcher = environment / "bin" / "paranam-trainer"
        launcher.write_text(
            "#!" + str(python) + "\nfrom paranam.__main__ import main\nmain()\n"
        )
        launcher.chmod(0o755)
    subprocess.run(
        [
            str(environment / "bin" / "python"),
            "-c",
            "import sys, paranam; print(sys.executable); print(paranam.__file__); print(paranam.__version__)",
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
