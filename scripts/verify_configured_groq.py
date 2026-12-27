"""Verify at most six configured Groq requests with approved public excerpts."""

import argparse
import json
import logging
import os
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ("What is drug absorption?", "What is drug metabolism?", "What is bioavailability?")


class Metrics(logging.Handler):
    def __init__(self):
        super().__init__()
        self.calls = []
        self.usage = []
        self.checks = []

    def emit(self, record):
        if getattr(record, "provider_name", None) == "groq" and hasattr(record, "gateway_status"):
            self.calls.append(
                {
                    key: getattr(record, key)
                    for key in (
                        "gateway_status",
                        "gateway_error",
                        "latency_ms",
                        "token_usage",
                        "model_id",
                    )
                }
            )
        if hasattr(record, "application_usage"):
            self.usage.append(record.application_usage)
        if record.msg == "application_source_check":
            self.checks.append(record.result)


def main():
    menu = argparse.ArgumentParser(description=__doc__)
    menu.add_argument("--owner-confirmed-free-only", action="store_true", required=True)
    menu.add_argument("--continue-remaining", action="store_true")
    args = menu.parse_args()
    from ezcare_core.phase_c.runtime import key_from_environment

    key = key_from_environment().get_secret_value()
    if not key:
        raise RuntimeError("The existing Groq key is unavailable.")
    os.environ.update(
        GROQ_API_KEY=key,
        EZCARE_LOCAL_ENVIRONMENT="clean",
        EZCARE_LOCAL_AUTH_MODE="password",
        EZCARE_CHAT_PROVIDER="groq",
        EZCARE_GROQ_FREE_ONLY="1",
        EZCARE_CHAT_MODEL="openai/gpt-oss-20b",
        EZCARE_CHAT_MODEL_ALLOWLIST="openai/gpt-oss-20b",
        EZCARE_CHAT_REQUESTS_PER_MINUTE="6",
        EZCARE_CHAT_INPUT_BUDGET="16384",
        EZCARE_CHAT_OUTPUT_TOKENS="768",
        EZCARE_CHAT_TIMEOUT_SECONDS="15",
        EZCARE_HISTORICAL_PRODUCT_REPLAY="0",
    )
    from ezcare_core.local_auth import product_application

    records = []
    initial = ROOT / "local-data/application-provider-check.json"
    allowance = 6
    prompts = QUESTIONS
    ledger = initial
    if args.continue_remaining:
        prior = json.loads(initial.read_bytes())
        if prior["state"] != "closed" or prior["max_requests"] != 6:
            raise RuntimeError("The initial check must have a completed receipt.")
        allowance -= len(prior["gateway_completions"])
        prompts = (QUESTIONS[0], QUESTIONS[2])[: allowance // 2]
        if not prompts:
            raise RuntimeError("No complete generation and verification pair remains authorized.")
        ledger = initial.with_name("application-provider-check-continuation.json")
    with ledger.open("x", encoding="utf-8") as f:
        json.dump({"state": "opened", "max_requests": allowance, "cost_inr": 0}, f)
    metric = Metrics()
    log = logging.getLogger("ezcare_gateway.gateway")
    log.addHandler(metric)
    log.setLevel(logging.INFO)
    inference_log = logging.getLogger("ezcare_core.knowledge.application_inference")
    inference_log.addHandler(metric)
    inference_log.setLevel(logging.INFO)
    try:
        with TestClient(product_application()) as client:
            for prompt in prompts:
                started = time.monotonic()
                response = client.post("/api/v1/guest/chat", json={"message": prompt})
                raw = response.json() if response.status_code == 200 else {}
                answer = raw.get("knowledge") or {}
                records.append(
                    {
                        "http_status": response.status_code,
                        "answer_format": (answer.get("answer") or {}).get("format"),
                        "citations": len(answer.get("citations", [])),
                        "seconds": round(time.monotonic() - started, 3),
                    }
                )
    finally:
        log.removeHandler(metric)
        inference_log.removeHandler(metric)
        result = {
            "state": "closed",
            "max_requests": allowance,
            "cost_inr": 0,
            "conversation_checks": records,
            "gateway_completions": metric.calls,
            "provider_usage": metric.usage,
            "evidence_checks": metric.checks,
        }
        temporary = ledger.with_suffix(".tmp")
        temporary.write_text(json.dumps(result, indent=2), encoding="utf-8")
        temporary.replace(ledger)
        print(json.dumps(result))


if __name__ == "__main__":
    main()
