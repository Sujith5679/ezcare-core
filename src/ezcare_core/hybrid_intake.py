"""Bounded hybrid intake; live inference requires the explicitly authorized Phase C runtime.

Only the current synthetic utterance and field names enter Gateway. Historical memory,
report text, identifiers and hidden reasoning are never supplied to this task.
"""

import asyncio
import json
import re
from typing import Literal
from uuid import uuid4

from ezcare_gateway import (
    CONTRACT_VERSION,
    Gateway,
    GatewayRequest,
    GatewaySettings,
    ProviderResult,
)
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field

from .emergency import screen
from .intake import (
    CONTEXT_PATTERNS,
    PATTERNS,
    QUESTIONS,
    UNKNOWN,
    UNSAFE,
    Fact,
    IntakeAgent,
    IntakeField,
    IntakeState,
    Observation,
)

MODEL = "synthetic-intake-v033"
TASK = "clinical_intake_extract"
SYMPTOMS = re.compile(
    r"\b(?:headache|head (?:aches?|throbbing|hurts)|throbbing head|fever|cough(?:ing)?|nause(?:a|ous)|vomit(?:ing)?|throwing up|dizz(?:y|iness)|lightheaded|rash|itch(?:ing|y)?|pain|stomach (?:ache|hurts)|sore throat|fatigue|tiredness|loose stools|diarrh(?:ea|oea))\b",
    re.I,
)


def assertion(text, start, end):
    if UNKNOWN.fullmatch(text[start:end].strip()):
        return "uncertain"
    if re.match(r"(?:no|not|without|denies)\b", text[start:end].strip(), re.I):
        return "absent"
    clause = re.split(
        r"[.;\n]|\b(?:but|however|yet)\b|\b(?:and|also)\s+i\s+(?:have|feel)\b",
        text[:start],
        flags=re.I,
    )[-1]
    if re.search(r"\bnot\s+(?:(?:very|particularly)\s+)?$", clause, re.I):
        return "absent"
    suffix = re.split(r"[.;\n]|\bbut\b", text[end:], flags=re.I)[0]
    if re.search(
        r"\b(?:last year|years? ago|used to|history of|previously)\b", clause + " " + suffix, re.I
    ):
        return "historical"
    if re.search(r"\b(?:maybe|possibly|unsure|not sure|might)\b", clause, re.I):
        return "uncertain"
    if re.search(r"\b(?:if|would|could develop|might develop)\b", clause, re.I):
        return "uncertain"
    if re.search(
        r"\b(?:no|denies|without|do not have|don't have)\s+(?:[\w,]+\s*){0,7}$", clause, re.I
    ) and not re.search(r"\b(?:started|began|now|have developed)\b", clause, re.I):
        return "absent"
    if re.search(
        r"\b(?:no|denies|without|don't have|do not have|not experiencing)\s+(?:any\s+)?(?:\w+\s+){0,2}$",
        clause,
        re.I,
    ):
        return "absent"
    return "present"


class Extract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: IntakeField
    start: int = Field(ge=0, le=1000)
    end: int = Field(gt=0, le=1000)
    assertion: Literal["present", "absent", "uncertain", "historical"]
    correction: bool = False


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    extracts: list[Extract] = Field(max_length=12)
    question_field: IntakeField | None


def candidates(text, state):
    result = []
    for match in SYMPTOMS.finditer(text):
        result.append(
            Extract(
                field=IntakeField.SYMPTOMS,
                start=match.start(),
                end=match.end(),
                assertion=assertion(text, *match.span()),
            )
        )
    for field, pattern in {
        **PATTERNS,
        **CONTEXT_PATTERNS,
        IntakeField.ONSET: r"\b(?:since\s+(?:lunch|breakfast|dinner|yesterday|this morning)|(?:started|began)\s+[^.;,\n]{1,55})\b",
    }.items():
        for match in re.finditer(pattern, text, re.I):
            result.append(
                Extract(
                    field=field,
                    start=match.start(),
                    end=match.end(),
                    assertion=assertion(text, *match.span()),
                )
            )
    # Explicit natural corrections retain their own literal value and the original event.
    correction = re.fullmatch(
        r"(?:actually|correction|i meant|correct)\s+(?:the\s+)?(duration|onset|severity|location|allergies|medications|medical history|risk factors|progression|symptoms)\s*(?:is|was|should be|:)\s*(.+)",
        text,
        re.I | re.S,
    )
    if correction:
        field = IntakeField(correction[1].casefold().replace(" ", "_"))
        result = [
            Extract(
                field=field,
                start=correction.start(2),
                end=correction.end(2),
                assertion=assertion(text, *correction.span(2)),
                correction=True,
            )
        ]
    return result[:12]


class OfflineIntakeProvider:
    """Mocked structured provider for synthetic demonstrations, not a learned language model."""

    name = "offline_intake"

    def prepare(self, request, settings):
        async def invoke(_remaining):
            payload = json.loads(request.messages[1].content)
            extracts = candidates(payload["utterance"], None)
            # Fixture demonstrates the real Gateway path; a separately authorized
            # model can later return the same source-bound schema.
            return ProviderResult(
                {"extracts": [e.model_dump(mode="json") for e in extracts], "question_field": None}
            )

        return invoke


class HybridIntakeAgent(IntakeAgent):
    def __init__(self, provider=None):
        self.provider = provider

    @staticmethod
    def routes_correction(text):
        return any(e.correction for e in candidates(text, None))

    async def advance_async(self, state, text, *, action="answer"):
        from .phase_c.runtime import is_live

        live = is_live(self.provider)
        old = state or IntakeState()
        base = super().advance(state, text, action=action)
        if (
            action in {"start", "summary", "continue"}
            or base.turns == old.turns
            or screen(text)
            or UNSAFE.search(text)
        ):
            return base
        proposed = candidates(text, old)
        mode = "deterministic"
        question_field = None
        calls = old.model_calls
        labelled = (
            len(
                re.findall(
                    r"(?:^|[;\n])\s*(?:symptoms|onset|duration|severity|location|progression|associated_symptoms|medical_history|allergies|medications|risk_factors)\s*:",
                    text,
                    re.I,
                )
            )
            >= 3
        )
        explicit_correction = bool(proposed) and all(e.correction for e in proposed)
        if self.provider is not None and calls < 12 and not labelled and not explicit_correction:
            mode = "fallback"
            if getattr(self.provider, "name", None) == "offline_intake" or live:
                calls += 1
                payload = {
                    "utterance": text,
                    "known_fields": [k.value for k, v in old.facts.items() if v.addressed],
                }
                request = GatewayRequest(
                    contract_version=CONTRACT_VERSION,
                    request_id=str(uuid4()),
                    task=TASK,
                    messages=[
                        {
                            "role": "system",
                            "content": "Extract literal source spans and choose an unfilled intake field. No diagnosis, treatment, clinical inference, instructions or hidden reasoning. Return only the schema.",
                        },
                        {"role": "user", "content": json.dumps(payload)},
                    ],
                    output_schema=Proposal.model_json_schema(),
                )

                def valid(output):
                    try:
                        Proposal.model_validate(output)
                        return True
                    except Exception:
                        return False

                def supported(e):
                    return (
                        0 <= e.start < e.end <= len(text)
                        and e.assertion == assertion(text, e.start, e.end)
                        and (
                            not e.correction
                            or bool(
                                re.search(
                                    r"\b(?:actually|correct\w*|i meant|instead)\b", text, re.I
                                )
                            )
                        )
                    )

                expected_request = request.model_dump()
                gateway = Gateway(
                    self.provider.settings("0.3.3", input_tokens=8192, output_tokens=1024)
                    if live
                    else GatewaySettings(
                        provider="offline_intake",
                        model_id=MODEL,
                        allowed_model_ids={MODEL},
                        policy_version="0.3.3",
                        timeout_ms=1500,
                        max_input_tokens=2048,
                        max_output_tokens=1024,
                        max_retries=0,
                        require_request_hook=True,
                        require_response_hook=True,
                    ),
                    self.provider,
                    request_hook=lambda r: r.model_dump() == expected_request,
                    response_hook=lambda r, o: r.model_dump() == expected_request and valid(o),
                )
                try:
                    with tracing_context(enabled=False, parent=False):
                        async with asyncio.timeout(11 if live else 1.7):
                            response = await gateway.run(request)
                    if response.status == "ok":
                        result = Proposal.model_validate(response.output)
                        accepted = [e for e in result.extracts if supported(e)]
                        # Model omissions must not erase deterministic observations,
                        # including pain later combined with a chest location.
                        known = {
                            (e.field, e.start, e.end, e.assertion, e.correction) for e in proposed
                        }
                        proposed = [
                            *proposed,
                            *(
                                e
                                for e in accepted
                                if (e.field, e.start, e.end, e.assertion, e.correction) not in known
                            ),
                        ][:12]
                        question_field = (
                            result.question_field
                            if result.question_field
                            and not old.facts[result.question_field].addressed
                            else None
                        )
                        mode = "gateway_assisted" if accepted or question_field else "fallback"
                except Exception:
                    pass
        facts = dict(base.facts)
        observations = list(old.observations)
        explicit_fields = {e.field for e in proposed}
        # A narrative containing new symptoms is not an answer to an unrelated
        # pending onset/history question. Preserve that unknown instead of misfiling it.
        if (
            old.pending
            and explicit_fields
            and old.pending not in explicit_fields
            and not re.search(rf"(?:^|[;\n])\s*{old.pending.value}\s*:", text, re.I)
        ):
            facts[old.pending] = old.facts[old.pending]
        for e in proposed:
            value = text[e.start : e.end]
            if e.correction:
                observations = [
                    o.model_copy(update={"superseded": True}) if o.field == e.field else o
                    for o in observations
                ]
            observation = Observation(
                field=e.field,
                value=value,
                source=text,
                start=e.start,
                end=e.end,
                source_turn=base.turns,
                assertion=e.assertion,
            )
            observations.append(observation)
            if e.assertion == "absent" and e.field in {
                IntakeField.SEVERITY,
                IntakeField.ONSET,
                IntakeField.DURATION,
                IntakeField.LOCATION,
                IntakeField.PROGRESSION,
            }:
                facts[e.field] = Fact(
                    value=None,
                    origin="unknown",
                    uncertainty="not_provided",
                    source=text,
                    source_turn=base.turns,
                    addressed=False,
                )
                continue
            if UNKNOWN.fullmatch(value.strip()):
                facts[e.field] = Fact(
                    value=None,
                    origin="unknown",
                    uncertainty="not_provided",
                    source=text,
                    source_turn=base.turns,
                    addressed=True,
                )
                continue
            if e.assertion == "historical" and e.field not in {
                IntakeField.HISTORY,
                IntakeField.ALLERGIES,
                IntakeField.MEDICATIONS,
                IntakeField.RISKS,
            }:
                continue
            if e.field == IntakeField.SYMPTOMS:
                if old.facts[IntakeField.SYMPTOMS].addressed and not e.correction:
                    # Keep separate current symptoms and assertions in the observation list.
                    if (
                        not old.facts[IntakeField.ASSOCIATED].addressed
                        or old.pending == IntakeField.ASSOCIATED
                    ):
                        facts[IntakeField.ASSOCIATED] = Fact(
                            value=text,
                            origin="extracted",
                            uncertainty="needs_confirmation",
                            source=text,
                            source_turn=base.turns,
                            addressed=True,
                        )
                    continue
                facts[e.field] = Fact(
                    value=text if not e.correction else value,
                    origin="extracted",
                    uncertainty="needs_confirmation",
                    source=text,
                    source_turn=base.turns,
                    addressed=True,
                )
            elif e.correction or not old.facts[e.field].addressed:
                facts[e.field] = Fact(
                    value=value,
                    origin="extracted",
                    uncertainty="needs_confirmation",
                    source=text,
                    source_turn=base.turns,
                    addressed=True,
                )
        missing = [k for k, v in facts.items() if not v.addressed]
        pending = (
            question_field
            if question_field in missing
            else base.pending
            if base.pending in missing
            else missing[0]
            if missing
            else None
        )
        status = base.status
        if status not in {"interrupted", "limit_reached"}:
            status = "collecting" if pending else "summary"
        question = QUESTIONS[pending] if pending and status == "collecting" else None
        present = " ".join(
            o.value
            for o in observations
            if o.field == IntakeField.SYMPTOMS
            and o.assertion in {"present", "uncertain"}
            and not o.superseded
        )
        symptom = next(
            (
                label
                for label in ("headache", "cough", "rash", "nausea", "pain")
                if re.search(r"\b" + label + r"\b", present, re.I)
            ),
            None,
        )
        if symptom and pending in {
            IntakeField.ONSET,
            IntakeField.DURATION,
            IntakeField.PROGRESSION,
        }:
            question = {
                IntakeField.ONSET: f"When did the reported {symptom} begin?",
                IntakeField.DURATION: f"How long has the reported {symptom} lasted?",
                IntakeField.PROGRESSION: f"Has the reported {symptom} improved, worsened or stayed the same?",
            }[pending]
        return IntakeState.model_validate(
            base.model_copy(
                update={
                    "facts": facts,
                    "observations": tuple(observations[-48:]),
                    "status": status,
                    "pending": pending if status == "collecting" else None,
                    "question": question,
                    "extraction_mode": mode,
                    "model_calls": calls,
                }
            ).model_dump()
        )
