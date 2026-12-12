import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import prepare_local_supabase as prepare  # noqa: E402
import verify_database_operations as operations  # noqa: E402
import verify_local_supabase as verify  # noqa: E402

PROJECT = "ezcare-core-test-123456789a"


@pytest.mark.parametrize("project", [None, "", " ", "bogus", "ezcare-core-local", PROJECT])
@pytest.mark.parametrize("runner", [operations, verify])
def test_invalid_target_stops_before_external_actions(monkeypatch, tmp_path, project, runner):
    def forbidden(*_args, **_kwargs):
        pytest.fail("Invalid target reached an external operation")

    monkeypatch.setattr(prepare, "LOCAL_DATA", tmp_path)
    monkeypatch.setattr(runner, "docker_environment", forbidden)
    monkeypatch.setattr(prepare, "run", forbidden)
    if runner is verify:
        monkeypatch.setattr(verify, "local_cli", forbidden)
    args = ["runner"] if project is None else ["runner", project]
    if runner is verify:
        args.append("--reset")
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        runner.main()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "bad_config", [{"project_id": "ezcare-core-local"}, {"api": {"port": 55321}}]
)
def test_disposable_target_rejects_mismatched_config(monkeypatch, tmp_path, bad_config):
    monkeypatch.setattr(prepare, "LOCAL_DATA", tmp_path)
    project = tmp_path / PROJECT
    config_dir = project / "supabase"
    config_dir.mkdir(parents=True)
    (project / ".ezcare-disposable").write_text(PROJECT)
    config = {
        "project_id": PROJECT,
        "api": {"port": 56321},
        "db": {"port": 56322, "shadow_port": 56320},
        "local_smtp": {"port": 56324},
    }
    (config_dir / "config.jsonc").write_text(json.dumps({**config, **bad_config}))
    with pytest.raises(SystemExit, match="expected local project"):
        prepare.disposable_project_config(PROJECT)


def test_reset_interrupt_cleans_only_the_verified_target(monkeypatch, tmp_path):
    config_dir = tmp_path / "supabase"
    config_dir.mkdir()
    (config_dir / ".env").write_text("TEST_KEY=value\n")
    calls = []

    def run(*args, env):
        calls.append((args, env))
        if args[1] == "status":
            return "{}"
        raise KeyboardInterrupt

    monkeypatch.setattr(
        verify, "disposable_project_config", lambda project: (tmp_path, {"project_id": project})
    )
    monkeypatch.setattr(verify, "local_cli", lambda _: ("cli",))
    monkeypatch.setattr(verify, "docker_environment", dict)
    monkeypatch.setattr(verify, "verify_local_status", lambda *_: None)
    monkeypatch.setattr(verify, "verify_running_containers", lambda *_: {})
    monkeypatch.setattr(verify, "run", run)
    monkeypatch.setattr(
        verify,
        "stop_project",
        lambda cli, project, env, *, disposable: calls.append((cli, project, env, disposable)),
    )
    monkeypatch.setattr(sys, "argv", ["runner", PROJECT, "--reset"])
    with pytest.raises(KeyboardInterrupt):
        verify.main()
    assert calls == [
        (("cli", "status", "-o", "json"), {}),
        (("cli", "db", "reset", "--no-seed"), {"EZCARE_DISPOSABLE_RESET_PROJECT": PROJECT}),
        (("cli",), PROJECT, {}, True),
    ]


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, True),
        ({"actor_username": "other@example.test"}, False),
        ({"actor_name": "Untrusted name"}, False),
        ({"traits": {"factor_type": "totp", "factor_status": "verified"}}, True),
        ({"traits": {"secret": "synthetic-secret"}}, False),
        ({"traits": {"user_id": "arbitrary-name"}}, False),
        ({"request_id": "request-id"}, False),
    ],
)
def test_amended_auth_audit_fields(changes, expected):
    email = "generated@example.test"
    event = {"actor_username": email, "action": "login", **changes}
    assert operations.approved_audit_event(event, {email}) is expected
