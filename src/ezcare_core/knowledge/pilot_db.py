"""Local socket transport for the isolated Supabase PostgreSQL pilot."""

import base64
import json
import re
import subprocess

from .documents import canonical, digest
from .registry import PROJECT_ROOT, KnowledgeError

CONTAINER = "ezcare-b2-pilot"
MIGRATIONS = (
    "20261207000100_enable_vector.sql",
    "20261212000100_knowledge_pilot_storage.sql",
    "20261212000200_knowledge_pilot_operations.sql",
    "20261212000300_knowledge_pilot_retrieval.sql",
    "20261212000400_knowledge_pilot_authority_and_terms.sql",
    "20261212000500_knowledge_pilot_term_scope.sql",
    "20261212000600_knowledge_pilot_ann_candidates.sql",
    "20261212000700_knowledge_hybrid_retrieval.sql",
)
PSQL = (
    "exec",
    "-i",
    "--user",
    "postgres",
    CONTAINER,
    "psql",
    "-XqwAt",
    "-v",
    "ON_ERROR_STOP=1",
    "-P",
    "pager=off",
    "-U",
    "supabase_admin",
    "-d",
    "postgres",
)
ROLES = {
    "read": "ezcare_knowledge_read",
    "hybrid": "ezcare_knowledge_read",
    "control": "ezcare_knowledge_ingest",
    "stage": "ezcare_knowledge_ingest",
}


def docker(args, data=b"", timeout=180, *, deadline_aware=False):
    try:
        result = subprocess.run(
            ("docker", *args),
            input=data,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        if deadline_aware:
            raise TimeoutError("The isolated pilot read reached its deadline.") from None
        raise KnowledgeError("The local isolated pilot database did not respond.") from None
    except OSError:
        raise KnowledgeError("The local isolated pilot database did not respond.") from None
    if result.returncode:
        codes = re.findall(rb"ERROR:\s+([0-9A-Z]{5})(?:\s|$)", result.stderr)
        if deadline_aware and b"57014" in codes:
            raise TimeoutError("The isolated pilot statement reached its deadline.")
        state = f" ({codes[0].decode()})" if codes else ""
        raise KnowledgeError(f"The local pilot database rejected the operation{state}.")
    return result.stdout


def verify_container():
    rows = json.loads(docker(("inspect", "--type", "container", CONTAINER)))
    item = rows[0]
    image = json.loads((PROJECT_ROOT / "supabase/images.lock.json").read_text(encoding="utf-8"))[
        "db"
    ]
    if (
        item["Config"]["Image"] != image
        or item["Config"]["Labels"].get("org.ezcare.scope") != "knowledge-b2"
        or item["HostConfig"]["NetworkMode"] != "none"
        or item["HostConfig"]["PortBindings"]
        or set(item["NetworkSettings"]["Networks"]) != {"none"}
        or any(m["Type"] == "bind" for m in item["Mounts"])
    ):
        raise KnowledgeError("The B2 database is outside its isolated pinned container boundary.")
    values = (
        sql("select current_setting('listen_addresses'), current_setting('server_version_num');\n")
        .decode()
        .strip()
    )
    if values != "|170012":
        raise KnowledgeError("The pilot requires PostgreSQL 17.12 with TCP disabled.")


def sql(command, *, atomic=False, timeout=None):
    options = ("-1", "-f", "-") if atomic else ("-f", "-")
    if timeout is not None:
        return docker(
            (*PSQL, *options),
            (r"\set VERBOSITY sqlstate" + "\n" + command).encode(),
            timeout,
            deadline_aware=True,
        )
    return docker((*PSQL, *options), (r"\set VERBOSITY sqlstate" + "\n" + command).encode())


def call(operation, payloads, *, timed=False, timeout=None):
    role = ROLES[operation]
    timeout_ms = 60_000 if timeout is None else max(1, min(60_000, int(timeout * 1000)))
    script = []
    for payload in payloads:
        data = base64.b64encode(canonical(payload)).decode()
        script.extend(
            ("begin;", f"set local role {role};", f"set local statement_timeout = {timeout_ms};")
        )
        if payload.get("action") in {"approx", "ann"}:
            script.extend(
                (
                    "set local hnsw.ef_search = 120;",
                    "set local hnsw.iterative_scan = 'strict_order';",
                    "set local enable_seqscan = off;",
                )
            )
        bound = f"knowledge_private.{operation}(convert_from(decode($1,'base64'),'UTF8')::jsonb)"
        statement = f"select {bound}"
        if timed:
            statement = (
                "with start_clock as materialized (select clock_timestamp() as started), "
                f"outcome as materialized (select started, {bound} as value from start_clock) "
                "select jsonb_build_object('ms',extract(epoch from clock_timestamp()-started)*1000,"
                "'result',value) from outcome"
            )
        script.extend(
            (
                statement,
                "\\bind " + data,
                "\\g",
                "commit;",
            )
        )
    command = "\n".join(script) + "\n"
    response = sql(command) if timeout is None else sql(command, timeout=timeout)
    return [json.loads(line) for line in response.splitlines()]


def initialize(approved):
    verify_container()
    files = {
        name: (PROJECT_ROOT / "supabase/migrations" / name).read_text(encoding="utf-8")
        for name in MIGRATIONS
    }
    receipt = {name: digest(source.encode()) for name, source in files.items()}
    present = sql("select to_regclass('knowledge_private.migration_receipt') is not null;\n")
    if present.strip() == b"t":
        result = json.loads(sql("select hashes from knowledge_private.migration_receipt;\n"))
        if result != {name: receipt[name] for name in MIGRATIONS[: len(result)]}:
            raise KnowledgeError("Deployed B2 migration checksums differ from the reviewed files.")
        remaining = "\n".join(files[name] for name in MIGRATIONS[len(result) :])
        if remaining:
            sql(
                remaining
                + f"""
set local role ezcare_knowledge_owner;
update knowledge_private.migration_receipt set hashes='{canonical(receipt).decode()}'::jsonb;
reset role;
""",
                atomic=True,
            )
        return receipt
    if any(not re.fullmatch(r"[a-z][a-z_]*:[a-z0-9_]+(?::[a-z0-9_]+)?", doc) for doc in approved):
        raise KnowledgeError("The approved pilot contains an invalid source identifier.")
    allowlist = ",\n".join(f"('{doc}')" for doc in approved)
    install = f"""
set local role ezcare_knowledge_owner;
insert into knowledge_private.approved_cohort values {allowlist};
insert into knowledge_private.migration_receipt values (true, '{canonical(receipt).decode()}'::jsonb);
reset role;
"""
    sql("\n".join(files.values()) + install, atomic=True)
    return receipt
