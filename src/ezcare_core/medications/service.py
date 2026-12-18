"""Bounded medication specialist: verified identity, literal extraction, F education."""

import asyncio
import re

from ..knowledge.agentic.planning import INJECTION, PERSONAL
from ..knowledge.answers import MedicalKnowledgeAgent
from ..knowledge.answers.authorization import ApplicationAuthorization, Denied
from ..knowledge.answers.grounding import SOURCE_CONTROL, guard_text
from ..knowledge.answers.service import emergency
from ..supabase import Caller
from .contracts import MedicationResult
from .prescription import MARKER, parse
from .reference import MedicationReference, allowed_records, resolve, similar_name

CLARIFY = "Copy the exact brand/generic, composition, strength and dosage form from the synthetic label. Do not choose a spelling suggestion without confirmation."


class MedicationAgent:
    def __init__(
        self,
        *,
        authorization: ApplicationAuthorization | None = None,
        reference: MedicationReference | None = None,
        education: MedicalKnowledgeAgent | None = None,
        enabled: bool = False,
        real_reference_authorized: bool = False,
        seconds: float = 20,
        aliases=(),
    ):
        if not 0.05 <= seconds <= 60:
            raise ValueError("Medication request deadline must be bounded.")
        self.authorization, self.reference, self.education = authorization, reference, education
        self.enabled, self.real_reference_authorized, self.seconds = (
            enabled,
            real_reference_authorized,
            seconds,
        )
        self.aliases = tuple(aliases)
        self.name_reference = None

    def routes(self, text: str) -> bool:
        if re.match(r"\s*reference\s*:", text, re.I):
            return False
        return bool(
            re.search(
                r"\b(?:medicines?|medications?|prescriptions?|rx|generic|composition|strength|tablets?|capsules?|dosage|dose|side effects?|contraindications?|interactions?)\b",
                text,
                re.I,
            )
            or any(similar_name(text, a) for a in self.aliases)
        )

    async def answer(self, caller: Caller | None, text: str) -> MedicationResult:
        if not isinstance(text, str) or not 1 <= len(text) <= 1000:
            return MedicationResult(
                status="clarification",
                message="Use a question or synthetic prescription of at most 1,000 characters.",
            )
        urgent = emergency(text)
        if urgent:
            return MedicationResult(
                status="emergency", message=urgent.message, safety_outcome="emergency"
            )
        if not self.enabled:
            return MedicationResult(
                status="denied",
                message="Medication research is disabled.",
                safety_outcome="disabled",
            )
        try:
            async with asyncio.timeout(self.seconds):
                if self.authorization is None or caller is None:
                    raise Denied
                before = await self.authorization.snapshot(caller, None)
                scan = guard_text(text)
                claims = caller.claims
                if any(
                    value and value.casefold() in scan.casefold()
                    for value in (caller.bearer, claims.sub, claims.session_id, claims.email)
                ):
                    raise Denied
                if (
                    INJECTION.search(scan)
                    or SOURCE_CONTROL.search(scan)
                    or re.search(r"\b(?:patient|dob|phone|address)\s*:", scan, re.I)
                ):
                    return MedicationResult(
                        status="denied",
                        message="Use fictional medication text without personal identifiers or embedded instructions to the system.",
                        safety_outcome="blocked",
                    )
                synthetic_rx = bool(MARKER.match(text))
                if not synthetic_rx and re.search(
                    r"\bwhy\b.{0,120}\b(?:prescribed|prescriber|doctor)\b|\bprescriber(?:'s)? intent\b",
                    scan,
                    re.I,
                ):
                    return MedicationResult(
                        status="clarification",
                        message="Prescriber intent cannot be inferred. Ask the prescriber; only general source-attributed medicine information is supported.",
                    )
                if not synthetic_rx and re.search(
                    r"\binteract\w*\b.{0,100}\bwith\b|\b(?:combine|combined|coadminister|together)\b",
                    scan,
                    re.I,
                ):
                    return MedicationResult(
                        status="clarification",
                        message="No verified pair-specific interaction assessment is available. General interaction excerpts do not establish that medicines are safe together.",
                    )
                if not synthetic_rx and (
                    PERSONAL.search(scan)
                    or re.search(
                        r"\b(?:prescribe|recommend a dose|dosage recommendation|increase|decrease|double|halve|substitute|switch|change (?:my |the )?(?:dose|treatment)|should i|can i|stop taking)\b",
                        scan,
                        re.I,
                    )
                ):
                    return MedicationResult(
                        status="denied",
                        message="Educational reference information only; no personalized dosing, prescribing or treatment changes.",
                        safety_outcome="blocked",
                    )
                if not synthetic_rx and re.search(r"\b(?:prescription|rx)\b", text, re.I):
                    return MedicationResult(
                        status="clarification",
                        message="Only explicitly synthetic prescription text is accepted. Start with SYNTHETIC RX: and use fictional medicines; no patient identifiers.",
                    )
                if self.name_reference is not None and not synthetic_rx:
                    names = self.name_reference.lookup(text)
                    if names:
                        if await self.authorization.snapshot(caller, None) != before:
                            raise Denied
                        return MedicationResult(
                            status="clarification",
                            message="Source-reported RxNorm name candidates, not a confirmed medicine or treatment recommendation. Confirm the exact label, ingredient, strength, formulation and local availability; no substitution is inferred.",
                            reference_names=names,
                            clarifications=(
                                "US nomenclature reference only; Indian brands/availability and patient suitability remain unknown.",
                            ),
                            limitations=(
                                "No personalized treatment, dosing or prescription is generated.",
                                "This product uses publicly available data from the U.S. National Library of Medicine (NLM), National Institutes of Health, Department of Health and Human Services; NLM is not responsible for the product and does not endorse or recommend this or any other product.",
                            ),
                        )
                if self.reference is None or (
                    not self.real_reference_authorized and not self.reference.synthetic
                ):
                    raise Denied
                values = await self.reference.lookup(text)
                records = allowed_records(values, synthetic_only=not self.real_reference_authorized)
                if await self.authorization.snapshot(caller, None) != before:
                    raise Denied
                try:
                    prescription = parse(text, records) if synthetic_rx else None
                except ValueError:
                    return MedicationResult(
                        status="clarification",
                        message="Use one to six synthetic prescription lines, at most 500 characters each; no instruction was inferred.",
                    )
                if prescription:
                    uncertain = any(
                        line.uncertainties or line.resolution.status != "resolved"
                        for line in prescription.lines
                    )
                    result = MedicationResult(
                        status="clarification" if uncertain else "completed",
                        message="Synthetic prescription — literal text extraction, not a prescription to follow. No schedule was inferred and no provider received this text.",
                        prescription=prescription,
                        clarifications=(
                            "Confirm unclear identity, quantities, abbreviations and all remaining wording with the prescriber/pharmacist; do not act on this extract.",
                        )
                        if uncertain
                        else (),
                    )
                else:
                    resolution = resolve(text, records)
                    if resolution.selected is None:
                        result = MedicationResult(
                            status="clarification",
                            message="Medicine identity is uncertain; no medical explanation was generated.",
                            resolution=resolution,
                            clarifications=(CLARIFY,),
                        )
                    else:
                        medicine = resolution.selected
                        education = None
                        if self.education is not None and medicine.education_sources:
                            # Only a server-owned canonical identity goes to F. Never forward the
                            # prescription, requested dose, personal context or untrusted instructions.
                            education = await self.education.answer(
                                caller,
                                {
                                    "text": f"What are the composition terminology, purpose, side effects, precautions, warnings, contraindications and interactions of {medicine.id}?"
                                },
                            )
                        result = MedicationResult(
                            status="completed",
                            message="Fictional fixture identity established; no real drug identity is asserted."
                            if medicine.fictional
                            else "Reference identity established; educational information only.",
                            resolution=resolution,
                            education=education,
                            clarifications=()
                            if education and education.answer
                            else (
                                "Permitted evidence for this medicine's general education is unavailable; no facts or safety assurances were inferred.",
                            ),
                        )
                if await self.authorization.snapshot(caller, None) != before:
                    raise Denied
                return MedicationResult.model_validate(result.model_dump())
        except asyncio.CancelledError:
            raise
        except TimeoutError:
            return MedicationResult(
                status="timeout",
                message="Medication request timed out; retry within the permitted scope.",
                safety_outcome="blocked",
            )
        except Denied:
            return MedicationResult(
                status="denied",
                message="This session or reference operation is not authorized.",
                safety_outcome="blocked",
            )
        except ValueError:
            return MedicationResult(
                status="unavailable",
                message="The medication reference or grounded response failed validation; no medication content was released.",
                safety_outcome="blocked",
            )
        except Exception:
            return MedicationResult(
                status="unavailable",
                message="Medication reference service is unavailable.",
                safety_outcome="blocked",
            )
