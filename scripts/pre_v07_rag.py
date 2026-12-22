"""Prepare exact local E5 inputs and run an authenticated browser comparison."""

import argparse
import os


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--clean-landing", action="store_true")
    parser.add_argument("--public-ui-only", action="store_true")
    args = parser.parse_args()
    if args.public_ui_only and not args.clean_landing:
        parser.error("Public UI verification requires --clean-landing")
    os.environ["EZCARE_LOCAL_ENVIRONMENT"] = "clean" if args.clean_landing else "development"
    from phase_e_browser import main as browser

    from ezcare_core.knowledge.documents import canonical, digest
    from ezcare_core.knowledge.realtime.backend import load_reference
    from ezcare_core.knowledge.registry import PROJECT_ROOT
    from ezcare_core.knowledge.selection.execution_manifest import (
        implementation_pins,
        runtime_identity,
    )
    from ezcare_core.pre_v07.retrieval import COMPONENT, RetrievalPermit, application

    if args.clean_landing:
        factory = None
        if args.public_ui_only:
            from ezcare_core.config import Settings
            from ezcare_core.main import create_app

            def factory(_):
                return create_app(Settings(_env_file=None))

        browser(
            product_landing=True,
            app_factory=factory,
            result_home=PROJECT_ROOT
            / "local-data/clean-application"
            / ("public-browser" if args.public_ui_only else "browser"),
        )
        return

    permit = RetrievalPermit()
    if args.prepare:
        if COMPONENT in permit.permit.read()["components"]:
            raise PermissionError("Cannot replace execution reference after use")
        policy = permit.policy["local_retrieval"]
        source = permit.root / "corpus/selection-e31/executable-manifest.json"
        if digest(source.read_bytes()) != policy["historical_selection_manifest_sha256"]:
            raise PermissionError("Existing historical selection differs")
        gateway = PROJECT_ROOT.parent / "ezcare gateway"
        files = {
            p.relative_to(gateway).as_posix(): digest(p.read_bytes())
            for p in (gateway / "src").rglob("*.py")
        }
        if not files:
            raise RuntimeError("Existing Gateway missing")
        reference = permit.home / "dependency-reference.json"
        reference.write_bytes(canonical({"gateway_files": files}))
        pins = implementation_pins()
        for file in (
            reference,
            *(
                PROJECT_ROOT / "scripts" / name
                for name in (
                    "pre_v07_retrieval_worker.py",
                    "phase_f_retrieval_worker.py",
                    "phase_f_bootstrap.py",
                    "run_retrieval_service.py",
                )
            ),
        ):
            pins[file.relative_to(PROJECT_ROOT).as_posix()] = digest(file.read_bytes())
        (permit.home / "execution-reference.json").write_bytes(
            canonical(
                {
                    "permit_sha256": permit.pin,
                    "historical_reference_sha256": digest(canonical(load_reference(permit.root))),
                    "runtime": runtime_identity(),
                    "code_pins": pins,
                }
            )
        )
        print("Reference ready. No retrieval requests or inference executed.")
        return
    if not (permit.home / "execution-reference.json").is_file():
        raise RuntimeError("Prepare local references before starting the lease")
    permit.permit.start(COMPONENT)
    try:
        browser(app_factory=lambda _: application(), reference_only=True, result_home=permit.home)
    finally:
        permit.permit.close(COMPONENT)


if __name__ == "__main__":
    main()
