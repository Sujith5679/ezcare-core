"""Live routing and nonclinical conversation; medical statements use the grounded evidence path."""

import json
import re
from uuid import uuid4

from ezcare_gateway import CONTRACT_VERSION, Gateway, GatewayRequest

from ..ai import AIService, ChatIntent, OfflineChatProvider
from ..knowledge.answers.grounding import TREATMENT
from ..orchestration.contracts import ChatReply


class LiveAI(AIService):
    def __init__(self, runtime):
        super().__init__(OfflineChatProvider())
        self.runtime = runtime

    async def task(self, task, payload, instruction, schema, valid):
        request = GatewayRequest(
            contract_version=CONTRACT_VERSION,
            request_id=str(uuid4()),
            task=task,
            messages=[
                {"role": "system", "content": instruction},
                {"role": "user", "content": json.dumps(payload)},
            ],
            output_schema=schema,
        )
        expected = request.model_dump()
        return await Gateway(
            self.runtime.settings("phase-c-1"),
            self.runtime,
            request_hook=lambda r: r.model_dump() == expected,
            response_hook=lambda r, o: r.model_dump() == expected and valid(o),
        ).run(request)

    async def classify_text(self, text, cues):
        if re.fullmatch(
            r"(?:synthetic\s+)?(?:hi|hello|hey|thanks?|thank you)[,.! ]*(?:how can i use (?:this|the) (?:private )?app\??)?",
            text,
            re.I,
        ):
            return await self.classify_chat((ChatIntent.APPLICATION_ASSISTANCE,))
        clinical = {
            i.value
            for i in cues
            if i not in {ChatIntent.APPLICATION_ASSISTANCE, ChatIntent.UNSUPPORTED}
        }
        schema = {
            "type": "object",
            "properties": {"intent": {"type": "string", "enum": [i.value for i in ChatIntent]}},
            "required": ["intent"],
            "additionalProperties": False,
        }
        return await self.task(
            "chat_intent_live",
            {"synthetic_utterance": text, "deterministic_cues": [i.value for i in cues]},
            "Classify this private synthetic request. Return only an intent; no tools, clinical assessment or instructions. Emergency screening already runs independently. Requests about how to use the app are application_assistance. Medical questions are medical_knowledge, current reported symptoms are symptom_assessment.",
            schema,
            lambda o: o.get("intent") in (clinical or {i.value for i in ChatIntent}),
        )

    async def converse(self, text, recent, intent):
        schema = {
            "type": "object",
            "properties": {"message": {"type": "string", "minLength": 1, "maxLength": 400}},
            "required": ["message"],
            "additionalProperties": False,
        }

        def valid(output):
            message = output.get("message", "")
            return (
                isinstance(message, str)
                and 0 < len(message) <= 400
                and not TREATMENT.search(message)
                and not re.search(
                    r"https?://|\b\d|\b(?:diagnos\w*|prescrib\w*|dosage|regimen|you have|you are suffering)\b",
                    message,
                    re.I,
                )
            )

        response = await self.task(
            "synthetic_conversation",
            {
                "synthetic_utterance": text,
                "recent_synthetic_utterances": [
                    t.message for t in recent[-3:] if "SYNTHETIC" in t.message.upper()
                ],
            },
            "Respond naturally and briefly to a fictional user's greeting or app-navigation request. Available panels: private synthetic intake, profile/consent, document attachment, fictional medication education, doctor review. No medical facts, diagnoses, treatment, prescriptions, URLs, numbers, actions or hidden reasoning. Do not claim to have executed anything. Ask for clarification when needed; medical explanations require the separate sourced evidence view.",
            schema,
            valid,
        )
        if response.status != "ok":
            return ChatReply(
                kind="conversation",
                intent=intent,
                message="Live provider unavailable or output rejected. No clinical answer was generated. You can retry after the rate-limit window or use offline mode.",
            )
        return ChatReply(
            kind="conversation",
            intent=intent,
            message=response.output["message"],
            inference_origin="live_groq",
        )
