"""Ordinary education inference with renewable operational limits."""

import asyncio
import logging
import os
import re
import time
from collections import deque

from ezcare_gateway import (
    ConfigurationError,
    ErrorCode,
    GatewaySettings,
    GroqProvider,
    OllamaProvider,
    ProviderFailure,
)

logger = logging.getLogger(__name__)
TASKS = {"grounded_explain", "grounded_verify"}


def bounded_env(name, default, minimum, maximum):
    value = int(os.getenv(name, str(default)))
    if not minimum <= value <= maximum:
        raise ConfigurationError()
    return value


class ApplicationInference:
    ordinary = True
    share_sources = True

    def __init__(self, provider, settings, requests_per_minute):
        self.provider = provider
        self.name = provider.name
        self.base_settings = settings
        self.requests_per_minute = requests_per_minute
        self.request_checks = {}
        self.started = deque()
        self.busy = asyncio.Lock()
        self.cooldown = 0.0

    @classmethod
    def from_env(cls):
        mode = os.getenv("EZCARE_CHAT_PROVIDER", "offline")
        if mode == "offline":
            return None
        if mode not in {"groq", "ollama"}:
            raise ConfigurationError()
        default_model = "medgemma2:e4b" if mode == "ollama" else "openai/gpt-oss-20b"
        model = os.getenv("EZCARE_CHAT_MODEL", default_model)
        allowed = frozenset(os.getenv("EZCARE_CHAT_MODEL_ALLOWLIST", default_model).split(","))
        if not re.fullmatch(r"[A-Za-z0-9./_:-]{1,100}", model) or model not in allowed:
            raise ConfigurationError()
        if mode == "groq" and (
            os.getenv("EZCARE_GROQ_FREE_ONLY") != "1" or not os.getenv("GROQ_API_KEY")
        ):
            raise ConfigurationError()
        if mode == "ollama" and os.getenv("EZCARE_OLLAMA_LOCAL_ONLY") != "1":
            raise ConfigurationError()
        context = bounded_env("EZCARE_OLLAMA_CONTEXT", 4096, 1024, 8192) if mode == "ollama" else 0
        output = bounded_env("EZCARE_CHAT_OUTPUT_TOKENS", 768 if not context else 384, 128, 1024)
        input_limit = bounded_env(
            "EZCARE_CHAT_INPUT_BUDGET", context - output if context else 16384, 512, 32768
        )
        if context and input_limit + output > context:
            raise ConfigurationError()
        rate = bounded_env("EZCARE_CHAT_REQUESTS_PER_MINUTE", 6 if not context else 3, 1, 30)
        timeout = bounded_env(
            "EZCARE_CHAT_TIMEOUT_SECONDS", 40 if context else 18, 4, 45 if context else 27
        )
        base = GatewaySettings(
            provider=mode,
            model_id=model,
            allowed_model_ids=allowed,
            timeout_ms=1000 * timeout,
            max_input_tokens=input_limit,
            max_output_tokens=output,
            require_request_hook=True,
            require_response_hook=True,
        )
        provider = (
            GroqProvider(
                os.environ["GROQ_API_KEY"],
                structured_outputs=model in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"},
            )
            if mode == "groq"
            else OllamaProvider(
                os.getenv("EZCARE_OLLAMA_ORIGIN", "http://127.0.0.1:11434"), context_size=context
            )
        )
        return cls(provider, base, rate)

    def settings(self, policy, *, input_tokens, output_tokens):
        return self.base_settings.model_copy(
            update={
                "policy_version": policy,
                "max_input_tokens": min(self.base_settings.max_input_tokens, input_tokens),
                "max_output_tokens": min(self.base_settings.max_output_tokens, output_tokens),
            }
        )

    def prepare(self, request, settings):
        if request.task not in TASKS or not request.context:
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
        invoke = self.provider.prepare(request, settings)

        async def run(seconds):
            check = self.request_checks.get(request.request_id)
            if check is None or await check() is not True:
                raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
            if self.busy.locked():
                raise ProviderFailure(ErrorCode.RATE_LIMITED)
            async with self.busy:
                now = time.monotonic()
                while self.started and self.started[0] <= now - 60:
                    self.started.popleft()
                if now < self.cooldown or len(self.started) >= self.requests_per_minute:
                    raise ProviderFailure(ErrorCode.RATE_LIMITED)
                self.started.append(now)
                try:
                    result = await invoke(seconds)
                    logger.info(
                        "application_provider_response",
                        extra={
                            "application_usage": {
                                "input_tokens": result.input_tokens,
                                "output_tokens": result.output_tokens,
                            },
                            "provider_name": self.name,
                        },
                    )
                    return result
                except ProviderFailure as exc:
                    if exc.code == ErrorCode.RATE_LIMITED:
                        self.cooldown = time.monotonic() + max(30, exc.retry_after or 0)
                    raise

        return run

    def event(self, status):
        logger.info(
            "application_source_check", extra={"result": status, "provider_name": self.name}
        )

    async def close(self):
        if self.name == "ollama":
            await self.provider.close()
        else:
            await self.provider.__aexit__()
