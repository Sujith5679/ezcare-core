"""Simulated Gateway source-planning suggestion with no execution privileges."""

from uuid import uuid4

from ezcare_gateway import (
    CONTRACT_VERSION,
    Gateway,
    GatewayRequest,
    GatewaySettings,
    ProviderResult,
    SuccessResponse,
)

ACTIONS = ("inspect_retained_catalogue", "defer_for_rights_review")
TASK = "synthetic_acquisition_plan"
MODEL = "offline-acquisition-fixture"


class Fixture:
    name = "offline_acquisition"

    def prepare(self, _request, _settings):
        async def choose(_remaining):
            return ProviderResult({"action": ACTIONS[0]})

        return choose


async def exercise(action, provider=None):
    if action not in ACTIONS:
        return {"accepted": False, "authorized_operations": 0}
    schema = {
        "type": "object",
        "required": ["action"],
        "additionalProperties": False,
        "properties": {"action": {"type": "string", "enum": list(ACTIONS)}},
    }
    request = GatewayRequest(
        contract_version=CONTRACT_VERSION,
        request_id=str(uuid4()),
        task=TASK,
        messages=[{"role": "user", "content": action}],
        output_schema=schema,
    )

    def input_guard(candidate):
        return candidate == request and not candidate.context

    def output_guard(candidate, output):
        return input_guard(candidate) and set(output) == {"action"} and output["action"] in ACTIONS

    settings = GatewaySettings(
        provider=Fixture.name,
        model_id=MODEL,
        allowed_model_ids={MODEL},
        policy_version="0.2.2",
        timeout_ms=500,
        max_input_tokens=256,
        max_output_tokens=32,
        max_retries=0,
        require_request_hook=True,
        require_response_hook=True,
    )
    result = await Gateway(
        settings,
        provider or Fixture(),
        request_hook=input_guard,
        response_hook=output_guard,
    ).run(request)
    accepted = isinstance(result, SuccessResponse)
    return {
        "accepted": accepted,
        "suggestion": result.output["action"] if accepted else None,
        "authorized_operations": 0,
        "mode": "synthetic_gateway_contract_0.1",
    }
