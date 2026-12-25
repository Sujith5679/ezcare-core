"""Local chat supervision and bounded, session-owned conversations."""

import re
import unicodedata
from collections.abc import Sequence

from ezcare_core.ai import ChatIntent
from ezcare_core.emergency import GUIDANCE
from ezcare_core.emergency import screen as emergency_screen

from .contracts import ChatReply, ChatTurn, HelpTopic, SupervisorState
from .limits import CONTEXT_TURNS

_HELP = {
    HelpTopic.BASICS: "I can help you find your demo profile, manage consent, sign in, or start a new conversation.",
    HelpTopic.PROFILE: "Open My profile from the patient menu. Use made-up details, then choose Save changes when you’re ready.",
    HelpTopic.CONSENT: "Open My consent from the patient menu. You can review your current choice, allow demo record storage and access, or withdraw consent.",
    HelpTopic.SIGN_IN: "Sign in with a test email ending in .test and enter the six-digit code from your sandbox inbox. A new code is needed after your session ends.",
    HelpTopic.CONVERSATION: "Choose New conversation at the top of the chat to clear this conversation and start again.",
}
_APPLICATION_HELP = {
    HelpTopic.BASICS: "I can help you find account settings, manage consent, sign in, or start a new conversation.",
    HelpTopic.PROFILE: "Open Account settings from the patient menu, edit your profile and select Save changes.",
    HelpTopic.CONSENT: "Open Privacy and consent from the patient menu. To manage saved conversations, use the history controls in Chat.",
    HelpTopic.SIGN_IN: "Enter your account email and use the latest six-digit code. Doctors and administrators also need their authenticator.",
    HelpTopic.CONVERSATION: _HELP[HelpTopic.CONVERSATION],
}

_EMERGENCY = GUIDANCE
_UNSUPPORTED = "I couldn’t match this to a supported request. Try asking how to use your demo profile, consent, or chat."
_UNAVAILABLE = {
    ChatIntent.MEDICAL_KNOWLEDGE: "Medical information",
    ChatIntent.MEDICATION_INFORMATION: "Medication information",
    ChatIntent.REPORT_INTERPRETATION: "Report interpretation",
    ChatIntent.SYMPTOM_ASSESSMENT: "Symptom assessment",
    ChatIntent.HEALTHCARE_DISCOVERY: "Healthcare discovery",
    ChatIntent.MONITORING: "Health monitoring",
}

_INTENT_CUES = {
    ChatIntent.REPORT_INTERPRETATION: r"\b(?:reports?|lab results?|test results?|blood tests?|scan results?|pdf)\b",
    ChatIntent.MEDICATION_INFORMATION: r"\b(?:medications?|medicines?|tablets?|drugs?|dose|dosages?|side effects?|take paracetamol)\b",
    ChatIntent.SYMPTOM_ASSESSMENT: r"\b(?:symptoms?|fever|headache|dizz(?:y|iness)|nausea|cough|rash|pain|vomiting)\b(?!\s+(?:mean|definition))",
    ChatIntent.HEALTHCARE_DISCOVERY: r"\b(?:hospitals?|clinics?|doctors? near|find (?:a |me a )?doctor|nearby doctor)\b",
    ChatIntent.MONITORING: r"\b(?:reminders?|follow[ -]?up|monitor(?:ing)?|track my|check[ -]?ins?)\b",
    ChatIntent.MEDICAL_KNOWLEDGE: r"\b(?:medical (?:knowledge|information)|health (?:education|information)|diabetes|hypertension|anemia|vaccines?|what is (?:asthma|malaria))\b",
}
_HELP_CUES = {
    HelpTopic.PROFILE: r"\b(?:profiles?|display name|date of birth)\b",
    HelpTopic.CONSENT: r"\b(?:consent|privacy settings|demo record storage)\b",
    HelpTopic.SIGN_IN: r"\b(?:sign[ -]?in|log[ -]?in|sign[ -]?out|one.time code|test email|otp)\b",
    HelpTopic.CONVERSATION: r"\b(?:new (?:chat|conversation)|reset (?:the )?chat|clear (?:the )?(?:chat|conversation))\b",
    HelpTopic.BASICS: r"\b(?:ezcare|sandbox|app assistance|what can you do|how do i use (?:this|the) app)\b|^(?:hello|hi|help)[!. ]*$",
}
_FOLLOW_UP = re.compile(r"^(?:and then|what next|what about that|how (?:can|do) i do that)[?.! ]*$")


def _signals(text: str, recent: Sequence[ChatTurn]) -> SupervisorState:
    normalized = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    normalized = " ".join(normalized.split())
    signals = emergency_screen(text)
    if signals:
        return {"urgent": True, "cues": (), "topic": None, "emergency_signals": signals}
    cues = tuple(
        intent for intent, pattern in _INTENT_CUES.items() if re.search(pattern, normalized)
    )
    topic = next((topic for topic, rule in _HELP_CUES.items() if re.search(rule, normalized)), None)
    if topic is not None:
        cues += (ChatIntent.APPLICATION_ASSISTANCE,)
    if not cues and _FOLLOW_UP.fullmatch(normalized):
        for turn in reversed(recent[-CONTEXT_TURNS:]):
            if turn.reply.kind == "emergency":
                break
            if turn.reply.intent not in {None, ChatIntent.UNSUPPORTED}:
                cues, topic = (turn.reply.intent,), turn.reply.topic
                break
    return {"urgent": False, "cues": cues or (ChatIntent.UNSUPPORTED,), "topic": topic}


def _expected_reply(state: SupervisorState, *, application: bool = False) -> ChatReply | None:
    if state["urgent"]:
        return ChatReply(
            kind="emergency",
            message=_EMERGENCY,
            emergency_signals=state.get("emergency_signals", ()),
        )
    intent = state.get("intent")
    if intent == ChatIntent.APPLICATION_ASSISTANCE and state["topic"] is not None:
        return ChatReply(
            kind="application_help",
            intent=intent,
            topic=state["topic"],
            message=(_APPLICATION_HELP if application else _HELP)[state["topic"]],
        )
    if intent == ChatIntent.UNSUPPORTED:
        return ChatReply(
            kind="unsupported",
            intent=intent,
            message="Try asking about your account, profiles, privacy or Chat."
            if application
            else _UNSUPPORTED,
        )
    if intent in _UNAVAILABLE:
        return ChatReply(
            kind="capability_unavailable",
            intent=intent,
            message=(
                f"{_UNAVAILABLE[intent]} is currently unavailable. I can help with using EzCare."
                if application
                else f"{_UNAVAILABLE[intent]} is unavailable in this sandbox. I can help with using EzCare."
            ),
        )
    return None


def emergency_reply(text: str) -> ChatReply | None:
    """Reuse the application's deterministic interruption without calling any model."""
    state = _signals(text, ())
    return _expected_reply(state) if state["urgent"] else None
