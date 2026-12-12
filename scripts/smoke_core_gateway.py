"""Run Core's nonclinical Gateway exercise with an offline provider by default."""

import argparse
import asyncio

from ezcare_gateway import (
    ConfigurationError,
    GatewayRequest,
    GatewaySettings,
    GroqProvider,
    Provider,
    ProviderCall,
    ProviderResult,
)
from pydantic import ValidationError

from ezcare_core.ai import SYNTHETIC_SHAPE_TASK, AIService, AISettings


class _OfflineProvider:
    name = "groq"

    def prepare(self, request: GatewayRequest, settings: GatewaySettings) -> ProviderCall:
        async def complete(_remaining_seconds: float) -> ProviderResult:
            return ProviderResult({"label": "circle"})

        return complete


async def exercise(provider: Provider, settings: AISettings) -> int:
    result = await AIService(provider, settings).run(SYNTHETIC_SHAPE_TASK)
    if result.status == "error":
        print(f"Structured exercise failed [{result.error.code}].")
        return 1
    print("Structured exercise passed.")
    return 0


async def smoke(*, live: bool) -> int:
    settings = AISettings()
    if not live:
        return await exercise(_OfflineProvider(), settings)
    async with GroqProvider.from_env() as provider:
        return await exercise(provider, settings)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Send one Groq request after owner approval."
    )
    args = parser.parse_args()
    try:
        return asyncio.run(smoke(live=args.live))
    except (ConfigurationError, ValidationError):
        print("Invalid local AI configuration.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
