"""Actual bounded SQL expiry erases only expired retained packet bodies."""

import asyncio
import os
import subprocess
from uuid import uuid4

import pytest

from ezcare_core.care.sources import ExpiryStore
from ezcare_core.clinical_memory.postgres import PSQL
from ezcare_core.knowledge.answers.authorization import Snapshot


@pytest.mark.skipif(
    os.getenv("EZCARE_TEST_CLINICAL_MEMORY") != "1", reason="Isolated synthetic PostgreSQL required"
)
def test_expiry_count_only_and_future_packet_untouched():
    expired, future = str(uuid4()), str(uuid4())
    actor, profile, memory, doctor = (str(uuid4()) for _ in range(4))

    def sql(query):
        return subprocess.run(
            PSQL, input=query.encode(), capture_output=True, check=True, timeout=8
        ).stdout.strip()

    try:
        for identity, offset in ((expired, -1), (future, 3600)):
            sql(
                f"insert into source_private.packets(id,patient,profile,family_revision,memory_profile,memory_revision,memory_epoch,doctor,doctor_revision,verification_revision,snapshot,snapshot_sha256,expires_at) values('{identity}','{actor}','{profile}',1,'{memory}',1,1,'{doctor}',1,1,'{{\"SYNTHETIC\":\"EXPIRY_CANARY\"}}','fixture',extract(epoch from clock_timestamp())::bigint+{offset});"
            )
        result = asyncio.run(ExpiryStore().dispatch(Snapshot("", "", "worker", "", 0), "expire"))
        assert set(result) == {"expired"} and 0 <= result["expired"] <= 16
        assert (
            sql(
                f"select not active and snapshot='{{}}'::jsonb and draft is null from source_private.packets where id='{expired}';"
            )
            == b"t"
        )
        assert (
            sql(
                f"select active and snapshot->>'SYNTHETIC'='EXPIRY_CANARY' from source_private.packets where id='{future}';"
            )
            == b"t"
        )
        denied = subprocess.run(
            PSQL,
            input=b"begin; set local role ezcare_source_runtime; select snapshot from source_private.packets; rollback;",
            capture_output=True,
            timeout=8,
        )
        assert denied.returncode != 0
    finally:
        sql(f"delete from source_private.packets where id in('{expired}','{future}');")
