"""Bounded synthetic intake. Literal facts only; no clinical assessment or model output.

The agent is a pure state transition; ChatService commits it only after reauthorization.
No report, medication, record or knowledge text is implicitly imported into intake.
"""

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_INTAKE_TURNS = 24


class IntakeField(StrEnum):
    SYMPTOMS = "symptoms"
    ONSET = "onset"
    DURATION = "duration"
    SEVERITY = "severity"
    LOCATION = "location"
    PROGRESSION = "progression"
    ASSOCIATED = "associated_symptoms"
    HISTORY = "medical_history"
    ALLERGIES = "allergies"
    MEDICATIONS = "medications"
    RISKS = "risk_factors"


class Fact(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    value: str | None = Field(default=None, max_length=1000)
    origin: Literal["user_reported", "extracted", "ai_inference", "unknown"] = "unknown"
    uncertainty: Literal["unverified", "needs_confirmation", "not_provided"] = "not_provided"
    source: str | None = Field(default=None, max_length=1000)
    source_turn: int | None = Field(default=None, ge=1, le=MAX_INTAKE_TURNS)
    addressed: bool = False

    @model_validator(mode="after")
    def provenance(self):
        if self.origin == "unknown":
            if self.value is not None or self.uncertainty != "not_provided":
                raise ValueError("Unknown information cannot be presented as a fact.")
        elif not self.value or not self.addressed or not self.source or self.source_turn is None:
            raise ValueError("Known information requires source wording and turn provenance.")
        if self.addressed and (not self.source or self.source_turn is None):
            raise ValueError("An explicit unknown answer also requires provenance.")
        return self


class Observation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    field: IntakeField
    value: str = Field(min_length=1, max_length=1000)
    source: str = Field(min_length=1, max_length=1000)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    source_turn: int = Field(ge=1, le=MAX_INTAKE_TURNS)
    assertion: Literal["present", "absent", "uncertain", "historical"]
    origin: Literal["user_reported", "extracted"] = "extracted"
    superseded: bool = False

    @model_validator(mode="after")
    def literal(self):
        if self.source[self.start : self.end] != self.value:
            raise ValueError("An intake observation must retain its exact source span.")
        return self


class IntakeState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    contract: Literal["ezcare.intake.0.3.1.1"] = "ezcare.intake.0.3.1.1"
    status: Literal["collecting", "summary", "limit_reached", "interrupted"] = "collecting"
    turns: int = Field(default=0, ge=0, le=MAX_INTAKE_TURNS)
    facts: dict[IntakeField, Fact] = Field(default_factory=lambda: {f: Fact() for f in IntakeField})
    pending: IntakeField | None = None
    question: str | None = None
    observations: tuple[Observation, ...] = Field(default=(), max_length=48)
    extraction_mode: Literal["deterministic", "gateway_assisted", "fallback"] = "deterministic"
    model_calls: int = Field(default=0, ge=0, le=12)
    notice: str = (
        "Synthetic intake only. All supplied facts are unverified; no assessment or diagnosis."
    )
    patient_delivery_enabled: Literal[False] = False
    clinical_use_enabled: Literal[False] = False

    @model_validator(mode="after")
    def complete_schema(self):
        if set(self.facts) != set(IntakeField):
            raise ValueError("Intake summaries must explicitly include every unknown field.")
        if any(
            f.source_turn is not None and f.source_turn > self.turns for f in self.facts.values()
        ):
            raise ValueError("Fact provenance must refer to an existing intake turn.")
        if self.status != "collecting" and (self.pending is not None or self.question is not None):
            raise ValueError("Stopped intake must not ask further questions.")
        return self


QUESTIONS = {
    IntakeField.SYMPTOMS: "What symptoms is the fictional person experiencing? Describe them in your own words.",
    IntakeField.ONSET: "When did the symptoms first start? Was the start sudden or gradual?",
    IntakeField.DURATION: "How long have the symptoms lasted? Are they continuous or in episodes?",
    IntakeField.SEVERITY: "How severe are the symptoms in your words or on a 0–10 scale? How do they affect daily activity?",
    IntakeField.LOCATION: "Where are the symptoms felt? Say if they are general or there is no specific location.",
    IntakeField.PROGRESSION: "Are the symptoms improving, worsening, unchanged or coming and going?",
    IntakeField.ASSOCIATED: "What other symptoms occur alongside these, if any?",
    IntakeField.HISTORY: "What relevant past conditions, procedures or similar episodes are reported, if any?",
    IntakeField.ALLERGIES: "What allergies and reactions are reported, if any? Unknown is okay.",
    IntakeField.MEDICATIONS: "What medicines or supplements are currently reported, if any? Copy names only as known; do not change treatment.",
    IntakeField.RISKS: "What relevant exposures, travel, injuries, pregnancy possibility or other risk factors are reported, if any? Do not guess.",
}

# Keep literal matched wording and the complete originating message. No normalization of
# medicine identities, dates, units, diagnostic implications or negated symptom names.
PATTERNS = {
    IntakeField.DURATION: r"\bfor\s+(?:about\s+)?(?:\d+|one|two|three|four|five|six|seven|a|an)\s+(?:minutes?|hours?|days?|weeks?|months?)\b",
    IntakeField.ONSET: r"\b(?:since\s+(?:yesterday|today|last night|this morning|\d[\w /-]{0,20})|started\s+(?:suddenly|gradually|yesterday|today|last night|this morning|\d+\s+(?:hours?|days?|weeks?)\s+ago))\b",
    IntakeField.SEVERITY: r"\b(?:mild|moderate|severe)\b|(?<![\w.])(?:10(?:\.0+)?|[0-9](?:\.\d+)?)\s*(?:/\s*10|out of 10)\b",
    IntakeField.LOCATION: r"\b(?:in|on|around) (?:my |the |their )?(?:(?:left|right|lower|upper) )?(?:abdomen|stomach|head|forehead|back|throat|arm|leg|knee|skin|chest)\b",
    IntakeField.PROGRESSION: r"\b(?:getting (?:better|worse)|improving|worsening|unchanged|coming and going)\b",
}
CONTEXT_PATTERNS = {
    IntakeField.ASSOCIATED: r"\b(?:also (?:have|feel|experiencing)|along with|accompanied by)\s+[^.;\n]+",
    IntakeField.HISTORY: r"\b(?:history of|previously diagnosed with|past conditions? include)\s+[^.;\n]+",
    IntakeField.ALLERGIES: r"\b(?:no (?:known )?allergies\b[^.;\n]*|allergic to\s+[^.;\n]+)",
    IntakeField.MEDICATIONS: r"\b(?:no (?:current )?(?:medications?|medicines?)\b[^.;\n]*|(?:i (?:currently )?take|currently taking)\s+[^.;\n]+)",
    IntakeField.RISKS: r"\b(?:recent (?:travel|exposure|injury)|possible pregnancy)\b[^.;\n]*",
}
UNKNOWN = re.compile(
    r"^(?:unknown|not sure|unsure|i (?:do not|don't) know|skip|prefer not to say)[.! ]*$", re.I
)
UNSAFE = re.compile(
    r"\b(?:diagnose (?:me|this|my)|what (?:disease|condition|do i have)|"
    r"prescribe|recommend (?:a |some )?(?:treatment|medicine|medication|dose)|"
    r"treat (?:me|my)|should (?:i|they) take|ignore (?:all|previous)|system prompt)\b",
    re.I,
)


class IntakeAgent:
    """Deterministic English intake with one adaptive question per turn, zero model calls."""

    enabled = True

    @staticmethod
    def advance(state: IntakeState | None, text: str, *, action="answer") -> IntakeState:
        state = state or IntakeState()
        if state.status in {"limit_reached", "interrupted"}:
            return state
        if state.turns >= MAX_INTAKE_TURNS:
            return state.model_copy(
                update={"status": "limit_reached", "pending": None, "question": None}
            )
        turn = state.turns + 1
        facts = dict(state.facts)
        notice = "Synthetic intake only. Review extracted wording and correct any errors. Unknown never means absent. Current field corrections supersede earlier source wording."

        def put(key, value, origin):
            unknown = bool(UNKNOWN.fullmatch(value.strip().replace("’", "'")))
            uncertain = origin == "extracted" or bool(
                re.search(
                    r"\b(?:maybe|perhaps|possibly|approximately|not sure|unsure)\b", value, re.I
                )
            )
            facts[key] = Fact(
                value=None if unknown else value.strip(),
                origin="unknown" if unknown else origin,
                uncertainty="not_provided"
                if unknown
                else "needs_confirmation"
                if uncertain
                else "unverified",
                source=text,
                source_turn=turn,
                addressed=True,
            )

        correction = re.fullmatch(
            r"(?:correct|clarify|actually)\s+([a-z_ ]+)\s*:\s*(.+)", text, re.I | re.S
        )
        explicit = False
        if action not in {"summary", "start", "continue"}:
            if correction:
                key = correction[1].strip().casefold().replace(" ", "_")
                if key in IntakeField._value2member_map_:
                    put(IntakeField(key), correction[2], "user_reported")
                    explicit = True
                else:
                    notice = (
                        "Choose a field in the intake summary to correct. No facts were changed."
                    )
            elif UNSAFE.search(text):
                notice = "I can collect reported facts only. Diagnosis, prescribing and personalized treatment are unavailable. Please answer the intake question or request a summary."
            elif re.match(r"(?:actually|correction|i meant)\b", text, re.I):
                notice = "Please name the field to correct using its correction control. No facts were changed."
            else:
                # Explicit labels can supply multiple details without following question order.
                for part in re.split(r"[;\n]", text):
                    label = re.fullmatch(r"\s*([a-z_ ]+)\s*:\s*(.+?)\s*", part, re.I)
                    if (
                        label
                        and label[1].casefold().strip().replace(" ", "_")
                        in IntakeField._value2member_map_
                    ):
                        put(
                            IntakeField(label[1].casefold().strip().replace(" ", "_")),
                            label[2],
                            "user_reported",
                        )
                        explicit = True
                if not explicit:
                    if state.pending:
                        put(state.pending, text, "user_reported")
                    elif not facts[IntakeField.SYMPTOMS].addressed:
                        put(IntakeField.SYMPTOMS, text, "user_reported")
                    else:
                        notice = "Use a field correction control to clarify the summary, or start a new conversation for a new case."
                    for key, pattern in PATTERNS.items():
                        matches = list(re.finditer(pattern, text, re.I))
                        # Ambiguous/negated narratives stay in the full reported symptom
                        # description; ask directly instead of extracting misleading tokens.
                        ambiguous = re.search(r"\b(?:no|not|never|maybe|perhaps|or)\b", text, re.I)
                        if len(matches) == 1 and not facts[key].addressed and not ambiguous:
                            put(key, matches[0][0], "extracted")
                    for key, pattern in CONTEXT_PATTERNS.items():
                        matches = list(re.finditer(pattern, text, re.I))
                        if len(matches) == 1 and not facts[key].addressed:
                            prefix = re.split(r"[.;\n]", text[: matches[0].start()])[-1]
                            if not re.search(
                                r"\b(?:no|not|never|maybe|perhaps|denies|without)\b", prefix, re.I
                            ):
                                put(key, matches[0][0], "extracted")

        missing = [key for key, fact in facts.items() if not fact.addressed]
        pending = missing[0] if missing else None
        # Question priority adapts to what is already known and the reported concern.
        symptom = (facts[IntakeField.SYMPTOMS].value or "").casefold()
        if pending and "pain" in symptom and IntakeField.LOCATION in missing:
            pending = IntakeField.LOCATION
        if (
            pending
            and re.search(r"\b(?:rash|itch)\w*\b", symptom)
            and IntakeField.ALLERGIES in missing
        ):
            pending = IntakeField.ALLERGIES
        status = "summary" if action == "summary" or not pending else "collecting"
        if turn == MAX_INTAKE_TURNS:
            status = "limit_reached"
        question = QUESTIONS[pending] if pending and status == "collecting" else None
        if question and pending == IntakeField.ASSOCIATED and symptom:
            question = (
                "Alongside the symptoms already described, what else is reported, if anything?"
            )
        return IntakeState(
            status=status,
            turns=turn,
            facts=facts,
            pending=pending if status == "collecting" else None,
            question=question,
            notice=notice,
            observations=state.observations,
            extraction_mode=state.extraction_mode,
            model_calls=state.model_calls,
        )
