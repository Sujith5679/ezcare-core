"""Opt-in simulated action selection through Gateway Contract 0.1."""

import asyncio
import json
from uuid import uuid4

from ezcare_gateway import (
    CONTRACT_VERSION,
    Gateway,
    GatewayRequest,
    GatewaySettings,
    ProviderResult,
    SuccessResponse,
)

ACTIONS = frozenset(
    {
        "search_independent_requirement",
        "verified_source_linked_alternative",
        "verified_section_heading_probe",
        "switch_to_weighted_hybrid",
        "deterministic_lexical_view",
    }
)
MODEL = "offline-agentic-action-fixture"
TASK = "synthetic_retrieval_action"


class FixtureProvider:
    name = "offline_agentic"

    def prepare(self, request, _settings):
        async def choose(_seconds):
            return ProviderResult({"action": json.loads(request.messages[0].content)[0]})

        return choose


async def exercise(phase, allowed_actions, provider=None):
    if (
        phase != "corrective_action"
        or not allowed_actions
        or len(allowed_actions) > len(ACTIONS)
        or len(set(allowed_actions)) != len(allowed_actions)
        or set(allowed_actions) - ACTIONS
    ):
        return None
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["action"],
        "properties": {"action": {"type": "string", "enum": list(allowed_actions)}},
    }
    request = GatewayRequest(
        contract_version=CONTRACT_VERSION,
        request_id=str(uuid4()),
        task=TASK,
        messages=[{"role": "user", "content": json.dumps(list(allowed_actions))}],
        output_schema=schema,
    )

    def input_guard(candidate):
        return candidate == request and not candidate.context

    def output_guard(candidate, output):
        return (
            input_guard(candidate)
            and set(output) == {"action"}
            and output["action"] in allowed_actions
        )

    settings = GatewaySettings(
        provider=FixtureProvider.name,
        model_id=MODEL,
        allowed_model_ids={MODEL},
        policy_version="0.2.2",
        timeout_ms=500,
        max_input_tokens=512,
        max_output_tokens=32,
        max_retries=0,
        require_request_hook=True,
        require_response_hook=True,
    )
    response = await Gateway(
        settings,
        provider or FixtureProvider(),
        request_hook=input_guard,
        response_hook=output_guard,
    ).run(request)
    return response.output["action"] if isinstance(response, SuccessResponse) else None


def fixture_advisor(phase, allowed_actions):
    return asyncio.run(exercise(phase, allowed_actions))
