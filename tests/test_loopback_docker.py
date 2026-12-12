import os
import subprocess
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def wrapper(tmp_path_factory):
    if os.name != "nt":
        pytest.skip("The local Supabase Docker wrapper runs on Windows.")

    directory = tmp_path_factory.mktemp("loopback-docker")
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    source = directory / "Stub.cs"
    source.write_text(
        """using System;
class Stub {
    static int Main(string[] args) {
        foreach (string argument in args)
            Console.WriteLine(argument);
        return Array.IndexOf(args, "fail") >= 0 ? 47 : 0;
    }
}""",
        encoding="ascii",
    )
    executable, child = directory / "Wrapper.exe", directory / "Stub.exe"
    for input_file, output_file in (
        (CORE / "scripts/LoopbackDocker.cs", executable),
        (source, child),
    ):
        subprocess.run(
            [str(compiler), "/nologo", f"/out:{output_file}", str(input_file)],
            check=True,
            capture_output=True,
        )
    return executable, {**os.environ, "EZCARE_REAL_DOCKER": str(child)}


@pytest.mark.parametrize(
    ("args", "bindings", "exit_code"),
    [
        (["create", "-p", "56322:5432", "stub"], {2: "127.0.0.1:56322:5432"}, 0),
        (
            ["create", "-p", "56321:8000", "--publish", "56324:8025/tcp", "stub"],
            {2: "127.0.0.1:56321:8000", 4: "127.0.0.1:56324:8025/tcp"},
            0,
        ),
        (["create", "-p", "56322:5432", "fail"], {2: "127.0.0.1:56322:5432"}, 47),
        (["create", "--env", "LABEL=A B", "stub", "echo", "hello"], {}, 0),
        (["image", "inspect", "stub"], {}, 0),
        (["container", "inspect", "stub"], {}, 0),
        (["volume", "rm", "supabase_db_ezcare-core-test-123456789a"], {}, 0),
        (
            ["network", "create", "--label", "managed=true", "supabase_network_ezcare-core-local"],
            {},
            0,
        ),
        (["run", "--rm", "--network", "supabase_network_ezcare-core-local", "stub"], {}, 0),
        (
            [
                "container",
                "prune",
                "--force",
                "--filter",
                "label=com.supabase.cli.project=ezcare-core-test-123456789a",
            ],
            {},
            0,
        ),
        (["exec", "service", "check", "--publish"], {}, 0),
    ],
)
def test_forwards_only_safe_arguments(wrapper, args, bindings, exit_code):
    executable, env = wrapper
    expected = [bindings.get(index, value) for index, value in enumerate(args)]
    result = subprocess.run(
        [str(executable), *args], env=env, capture_output=True, text=True, timeout=15
    )
    assert result.returncode == exit_code
    assert result.stdout.splitlines() == expected


@pytest.mark.parametrize(
    "args",
    [
        ["create", "-p"],
        ["create", "-p", "invalid", "stub"],
        ["create", "-p", "0.0.0.0:56322:5432", "stub"],
        ["create", "-p", "70000:5432", "stub"],
        ["create", "-p", "56320-56322:5432", "stub"],
        ["create", "--publish=56322:5432", "stub"],
        ["create", "-p56322:5432", "stub"],
        ["create", "--publish-all", "stub"],
        ["create", "-P", "stub"],
        ["create", "-itP", "stub"],
        ["create", "--network", "host", "stub"],
        ["create", "--net=host", "stub"],
        ["run", "--publish", "56322:5432", "stub"],
        ["run", "--publish-all", "stub"],
        ["run", "--network", "host", "stub"],
        ["container", "run", "--publish", "56322:5432", "stub"],
        ["container", "create", "--publish", "56322:5432", "stub"],
        ["compose", "up"],
        ["service", "update", "--publish-add", "56322:5432", "stub"],
        ["container", "prune", "--force"],
        ["network", "create", "--driver", "host", "supabase_network_ezcare-core-local"],
        ["network", "connect", "host", "supabase_db_ezcare-core-local"],
        ["volume", "rm", "supabase_db_ezcare-core-local"],
        ["volume", "rm", "supabase_db_ezcare-core-test-123456789a", "unrelated-volume"],
        [
            "volume",
            "prune",
            "--force",
            "--filter",
            "label=com.supabase.cli.project=ezcare-core-local",
        ],
        ["--context", "desktop-linux", "create", "-p", "56322:5432", "stub"],
    ],
)
def test_rejects_unsupported_publication_before_invoking_docker(wrapper, args):
    executable, env = wrapper
    result = subprocess.run(
        [str(executable), *args], env=env, capture_output=True, text=True, timeout=15
    )
    assert result.returncode == 1
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("authorized", "volume", "allowed"),
    [
        ("ezcare-core-test-123456789a", "supabase_db_ezcare-core-test-123456789a", True),
        ("ezcare-core-test-123456789a", "supabase_db_ezcare-core-test-123456789b", False),
        ("ezcare-core-local", "supabase_db_ezcare-core-local", False),
        ("", "supabase_db_ezcare-core-test-123456789a", False),
    ],
)
def test_force_volume_removal_requires_exact_disposable_reset_target(
    wrapper, authorized, volume, allowed
):
    executable, env = wrapper
    args = ["volume", "rm", "-f", volume]
    result = subprocess.run(
        [str(executable), *args],
        env={**env, "EZCARE_DISPOSABLE_RESET_PROJECT": authorized},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == (0 if allowed else 1)
    assert result.stdout.splitlines() == (args if allowed else [])
