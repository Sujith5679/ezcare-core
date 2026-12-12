"""Core-owned structured tasks executed through the public Gateway contract."""

import json
from dataclasses import dataclass
from enum import StrEnum
from uuid import uuid4

from ezcare_gateway import (
    CONTRACT_VERSION,
    ErrorCode,
    ErrorResponse,
    Gateway,
    GatewayRequest,
    GatewayResponse,
    GatewaySettings,
    Provider,
    ProviderCall,
    ProviderFailure,
    ProviderResult,
    RequestHook,
    ResponseHook,
)
from pydantic import Field, JsonValue, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "openai/gpt-oss-20b"
APPROVED_MODELS = frozenset({DEFAULT_MODEL})
SYNTHETIC_SHAPE_TASK = "synthetic_shape"
_SHAPE_PROMPT = "A fictional tile has a round edge and no corners. Return its shape."
_SHAPE_SCHEMA: dict[str, JsonValue] = {
    "type": "object",
    "properties": {"label": {"type": "string", "enum": ["circle", "square"]}},
    "required": ["label"],
    "additionalProperties": False,
}


class ChatIntent(StrEnum):
    MEDICAL_KNOWLEDGE = "medical_knowledge"
    MEDICATION_INFORMATION = "medication_information"
    REPORT_INTERPRETATION = "report_interpretation"
    SYMPTOM_ASSESSMENT = "symptom_assessment"
    HEALTHCARE_DISCOVERY = "healthcare_discovery"
    MONITORING = "monitoring"
    APPLICATION_ASSISTANCE = "application_assistance"
    UNSUPPORTED = "unsupported"


_CHAT_TASK = "chat_intent"
_CHAT_INSTRUCTION = "Choose one supported intent from the supplied routing cues."
_CHAT_MODEL = "synthetic-intent-fixture"
_CHAT_SCHEMA: dict[str, JsonValue] = {
    "type": "object",
    "properties": {"intent": {"type": "string", "enum": [intent.value for intent in ChatIntent]}},
    "required": ["intent"],
    "additionalProperties": False,
}


class OfflineChatProvider:
    """Deterministic structured fixture. This adapter has no transport or credentials."""

    name = "offline_chat"

    def prepare(self, request: GatewayRequest, settings: GatewaySettings) -> ProviderCall:
        if request.task != _CHAT_TASK or settings.model_id != _CHAT_MODEL:
            raise ProviderFailure(ErrorCode.CONFIGURATION_ERROR)

        async def classify(_remaining_seconds: float) -> ProviderResult:
            cues = json.loads(request.messages[1].content)
            return ProviderResult({"intent": cues[0]})

        return classify


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="EZCARE_AI_", frozen=True, hide_input_in_errors=True
    )

    model_id: str = DEFAULT_MODEL
    timeout_ms: int = Field(default=10_000, ge=1, le=10_000)
    max_input_tokens: int = Field(default=8192, ge=1, le=8192)
    max_output_tokens: int = Field(default=512, ge=1, le=512)

    @field_validator("model_id")
    @classmethod
    def allowed_model(cls, value: str) -> str:
        if value not in APPROVED_MODELS:
            raise ValueError("The configured model is unavailable for Core V0.1.")
        return value


def _check_shape_request(request: GatewayRequest) -> bool:
    return (
        request.task == SYNTHETIC_SHAPE_TASK
        and not request.context
        and request.output_schema == _SHAPE_SCHEMA
        and [message.model_dump() for message in request.messages]
        == [{"role": "user", "content": _SHAPE_PROMPT}]
    )


def _check_shape_response(request: GatewayRequest, output: dict[str, JsonValue]) -> bool:
    return request.task == SYNTHETIC_SHAPE_TASK and output == {"label": "circle"}


@dataclass(frozen=True, slots=True)
class _StructuredTask:
    prompt: str
    output_schema: dict[str, JsonValue]
    request_hook: RequestHook
    response_hook: ResponseHook


_TASKS = {
    SYNTHETIC_SHAPE_TASK: _StructuredTask(
        _SHAPE_PROMPT, _SHAPE_SCHEMA, _check_shape_request, _check_shape_response
    )
}


class AIService:
    def __init__(self, provider: Provider, settings: AISettings | None = None) -> None:
        self._provider = provider
        self._shape_settings = settings

    async def run(self, task: str) -> GatewayResponse:
        """Run a registered task using only its Core-owned prompt and schema."""
        request_id = str(uuid4())
        spec = _TASKS.get(task) if isinstance(task, str) else None
        if spec is None:
            return ErrorResponse.from_code(request_id, ErrorCode.INVALID_REQUEST)
        config = self._shape_settings if self._shape_settings is not None else AISettings()
        settings = GatewaySettings(
            provider="groq",
            model_id=config.model_id,
            allowed_model_ids=APPROVED_MODELS,
            policy_version="0.1",
            timeout_ms=config.timeout_ms,
            max_input_tokens=config.max_input_tokens,
            max_output_tokens=config.max_output_tokens,
            max_retries=0,
            require_request_hook=True,
            require_response_hook=True,
        )
        try:
            request = GatewayRequest(
                contract_version=CONTRACT_VERSION,
                request_id=request_id,
                task=task,
                messages=[{"role": "user", "content": spec.prompt}],
                output_schema=spec.output_schema,
            )
        except ValidationError:
            return ErrorResponse.from_code(request_id, ErrorCode.INVALID_REQUEST)
        return await self._run(request, settings, spec.request_hook, spec.response_hook)

    async def classify_chat(self, cues: tuple[ChatIntent, ...]) -> GatewayResponse:
        """Classify a finite set of routing cues without chat text or user identifiers."""
        request_id = str(uuid4())
        if (
            not 1 <= len(cues) <= len(ChatIntent)
            or any(not isinstance(cue, ChatIntent) for cue in cues)
            or len(set(cues)) != len(cues)
        ):
            return ErrorResponse.from_code(request_id, ErrorCode.INVALID_REQUEST)
        labels = [cue.value for cue in cues]
        messages = [
            {"role": "system", "content": _CHAT_INSTRUCTION},
            {"role": "user", "content": json.dumps(labels)},
        ]
        request = GatewayRequest(
            contract_version=CONTRACT_VERSION,
            request_id=request_id,
            task=_CHAT_TASK,
            messages=messages,
            output_schema=_CHAT_SCHEMA,
        )
        clinical = [
            cue.value
            for cue in cues
            if cue not in {ChatIntent.APPLICATION_ASSISTANCE, ChatIntent.UNSUPPORTED}
        ]

        def request_hook(candidate: GatewayRequest) -> bool:
            return (
                candidate.task == _CHAT_TASK
                and candidate.request_id == request_id
                and not candidate.context
                and candidate.output_schema == _CHAT_SCHEMA
                and [message.model_dump() for message in candidate.messages] == messages
            )

        def response_hook(candidate: GatewayRequest, output: dict[str, JsonValue]) -> bool:
            return request_hook(candidate) and output.get("intent") in (clinical or labels)

        settings = GatewaySettings(
            provider="offline_chat",
            model_id=_CHAT_MODEL,
            allowed_model_ids={_CHAT_MODEL},
            policy_version="0.2.1",
            timeout_ms=2_000,
            max_input_tokens=2048,
            max_output_tokens=32,
            max_retries=0,
            require_request_hook=True,
            require_response_hook=True,
        )
        return await self._run(request, settings, request_hook, response_hook)

    async def _run(
        self,
        request: GatewayRequest,
        settings: GatewaySettings,
        request_hook: RequestHook,
        response_hook: ResponseHook,
    ) -> GatewayResponse:
        gateway = Gateway(
            settings,
            self._provider,
            request_hook=request_hook,
            response_hook=response_hook,
        )
        return await gateway.run(request)
