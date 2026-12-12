"""Run the benchmark in its separately locked runtime."""

import hashlib
import os
import sys
from pathlib import Path


def _disable_probe_network(event, _args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("OpenVINO benchmarks run without network access.")


def main():
    core = Path(__file__).resolve().parents[1]
    core_site = core / ".venv" / "Lib" / "site-packages"
    if not core_site.is_dir():
        raise SystemExit("Create Core's locked Python environment first.")
    sys.path.extend((str(core / "src"), str(core_site)))
    if os.environ.get("EZCARE_B11_OPENVINO") == "1":
        optional_site = core / "local-data" / "b11-openvino"
        if not optional_site.is_dir():
            raise SystemExit("Install the optional pinned OpenVINO probe runtime first.")
        os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"
        sys.addaudithook(_disable_probe_network)
        sys.path.append(str(optional_site))
    from ezcare_core.knowledge.cli import main as cli

    native = os.environ.get("EZCARE_B1_DLL_DIRECTORY")
    if not native:
        return cli()
    directory = Path(native).resolve(strict=True)
    libraries = tuple(
        sorted(
            path
            for path in directory.iterdir()
            if path.name.lower()
            in {
                "msvcp140.dll",
                "msvcp140_1.dll",
                "vcruntime140.dll",
                "vcruntime140_1.dll",
            }
        )
    )
    if not libraries or any(
        not path.is_file() or path.stat().st_size > 8 * 2**20 for path in libraries
    ):
        raise SystemExit("Select a verified local Microsoft C++ runtime directory.")
    combined = hashlib.sha256()
    for path in libraries:
        combined.update(path.name.casefold().encode())
        combined.update(hashlib.sha256(path.read_bytes()).digest())
    os.environ["EZCARE_B1_NATIVE_FINGERPRINT"] = combined.hexdigest()
    with os.add_dll_directory(str(directory)):
        return cli()


if __name__ == "__main__":
    raise SystemExit(main())
