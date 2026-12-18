"""Source-specific normalization; logical collection and rights never imply clinical authority."""

import json
import re
from html.parser import HTMLParser

from ..benchmark_corpus import INDIVIDUAL_NARRATIVE
from ..corpus import Candidate
from ..documents import Section, html_sections
from ..oer import NO_AI, is_chapter, parse, rights
from ..quality_rules import INJECTION, PRIVATE_CONTACT
from ..registry import KnowledgeError
from ..research import jats_document
from .acquisition import decoded

COLLECTIONS = (
    "authoritative_clinical_evidence",
    "medical_textbooks",
    "research_publications",
    "supplementary_wikipedia",
    "medication_references",
    "patient_education",
    "medical_qa_discussion",
    "clinical_case_studies",
    "model_evaluation",
    "future_fine_tuning",
)


def permissions(license_id, *, community=False):
    permitted = license_id in {"cc_by_4_0", "cc0_1_0", "cc_by_sa_3_0", "cc_by_sa_4_0"}
    return {
        "rag": "conditional_attribution_item_exclusions" if permitted else "held",
        "fine_tuning": "held_share_alike_model_rights_review"
        if "_sa_" in license_id
        else "conditional_dataset_review"
        if permitted
        else "held",
        "evaluation": "conditional_attribution_no_clinical_validation" if permitted else "held",
        "redistribution": "conditional_attribution_share_alike"
        if "_sa_" in license_id
        else "conditional_attribution_item_exclusions"
        if permitted
        else "held",
        "clinical_use": "disabled",
        "community_curation": "pending" if community else "not_applicable",
    }


def privacy_hold(text):
    return bool(
        INDIVIDUAL_NARRATIVE.search(text)
        or INJECTION.search(text)
        or re.search(
            r"\b(?:my|our) (?:symptoms?|diagnosis|prescription|patient)|\bI (?:suffer|was diagnosed|have been diagnosed)|[\w.+-]+@[\w.-]+\.[a-z]{2,}",
            text,
            re.I,
        )
        or (
            re.search(r"\b(?:phone|contact me|patient name)\b", text, re.I)
            and PRIVATE_CONTACT.search(text)
        )
    )


def item(identity, title, sections, url, license_id, publisher, *, state="candidate", **metadata):
    return dict(
        identity=str(identity),
        title=title,
        sections=[s.model_dump() for s in sections],
        source_url=url,
        license_id=license_id,
        publisher=publisher,
        state=state,
        permissions=permissions(license_id),
        clinical_review="pending",
        clinical_authority=False,
        training_execution_authorized=False,
        **metadata,
    )


def export_parts(raw):
    """Exact slices for larger Pressbooks exports; preserve the old 150-chapter adapter/pins."""
    text = raw.decode("utf-8-sig")
    lines = [0, *(m.end() for m in re.finditer("\n", text))]

    class Split(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.depth, self.opened, self.parts = 0, None, []

        def offset_at_tag(self):
            line, column = self.getpos()
            return lines[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag in {
                "meta",
                "img",
                "link",
                "br",
                "hr",
                "input",
                "source",
                "wbr",
                "area",
                "base",
                "embed",
                "param",
                "track",
                "col",
            }:
                return
            self.depth += 1
            if self.depth > 128:
                raise KnowledgeError("Export nesting exceeds bound.")
            if is_chapter(tag, dict(attrs)) and self.opened is None:
                self.opened = (
                    self.depth,
                    self.offset_at_tag(),
                    self.getpos()[0],
                    dict(attrs).get("id"),
                )

        def handle_endtag(self, tag):
            if self.opened and self.depth == self.opened[0]:
                _, begin, line, anchor = self.opened
                end = text.find(">", self.offset_at_tag()) + 1
                if not anchor or len(self.parts) >= 500:
                    raise KnowledgeError("Missing chapter anchor or export chapter bound exceeded.")
                self.parts.append((text[begin:end].encode(), line, anchor))
                self.opened = None
            self.depth = max(0, self.depth - 1)

        def handle_startendtag(self, tag, attrs):
            if tag not in {
                "meta",
                "img",
                "link",
                "br",
                "hr",
                "input",
                "source",
                "wbr",
                "area",
                "base",
                "embed",
                "param",
                "track",
                "col",
            }:
                self.handle_starttag(tag, attrs)
                self.handle_endtag(tag)

    parser = Split()
    parser.feed(text)
    if not parser.parts or parser.opened:
        raise KnowledgeError("Incomplete or unrecognized export structure.")
    return parser.parts


def normalize(page, raw, *, parent=None, chemical_release=None):
    if len(raw) > 8 * 1024**2:
        raise KnowledgeError("Source envelope exceeds normalization cap.")
    kind, url = page["kind"], page["url"]
    if kind == "book":
        parent_rights = rights(parent) if parent else None
        if (
            not parent_rights
            or parent_rights["rights_state"] != "permitted_text_scope_with_conditions"
            or rights(raw)["no_ai_clause"]
        ):
            raise KnowledgeError("Book-level rights held.")
        result = []
        for part, line, anchor in export_parts(raw):
            decision = rights(part, parent_rights)
            if decision["rights_state"] != "permitted_text_scope_with_conditions":
                result.append(
                    item(
                        anchor,
                        anchor,
                        [],
                        url + "#" + anchor,
                        decision["license_id"],
                        "Open RN",
                        state="rights_held",
                    )
                )
                continue
            sections, locations, holds = parse(part)
            for location in locations:
                location["line"] += line - 1
            result.append(
                item(
                    anchor,
                    sections[0].heading or page["book"],
                    sections,
                    url + "#" + anchor,
                    decision["license_id"],
                    "Open RN / WisTech Open",
                    section_holds={str(i): h for i, h in enumerate(holds, 1) if h},
                    locations=locations,
                    edition_group=page["book"],
                    rights=decision,
                )
            )
        return result
    if kind == "research":
        c = Candidate(
            source="europe_pmc",
            category="reviews",
            directory="europe_pmc/reviews",
            domain=page["domain"],
            key=page["identity"].lower(),
            url=url,
            identifiers={"pmcid": page["identity"]},
        )
        doc = jats_document(c, raw, {})
        if doc.license_id not in {"cc_by_4_0", "cc0_1_0"} or NO_AI.search(raw.decode("utf-8-sig")):
            raise KnowledgeError("Article rights outside approved text scope.")
        return [
            item(
                page["identity"],
                doc.title,
                doc.sections,
                url,
                doc.license_id,
                doc.publisher,
                record=doc.model_dump(mode="json"),
                identifiers=doc.identifiers,
                authors=list(doc.authors),
                license_url=doc.license_url,
                attribution=doc.attribution,
                domain=page["domain"],
                freshness="source_revision_only; current retraction check not established",
            )
        ]
    data = json.loads(decoded(raw))
    if kind == "wikipedia":
        results = []
        for p in data.get("query", {}).get("pages", [])[:5]:
            revision = p.get("revisions", [None])[0]
            if not revision or p.get("missing"):
                continue
            body = revision["slots"]["main"]["content"]
            oldid = revision["revid"]
            results.append(
                item(
                    str(p["pageid"]),
                    p["title"],
                    [Section(heading=p["title"], text=body)],
                    "https://en.wikipedia.org/w/index.php?oldid=" + str(oldid),
                    "cc_by_sa_4_0",
                    "Wikipedia contributors",
                    state="supplementary_review_held",
                    revision=oldid,
                    revised_at=revision["timestamp"],
                    history_url="https://en.wikipedia.org/w/index.php?title="
                    + p["title"].replace(" ", "_")
                    + "&action=history",
                    references=re.findall(r"<ref\b[^>]*>(.*?)</ref>", body, re.S),
                    license_url="https://creativecommons.org/licenses/by-sa/4.0/",
                    source_format="wikitext; templates/media require review",
                )
            )
        return results
    if kind in {"questions", "answers", "comments"}:
        if data.get("error_id") or data.get("backoff"):
            raise KnowledgeError("API error/backoff response cannot normalize as content.")
        result = []
        for p in data.get("items", [])[:5]:
            if p.get("question_id", 1037) != 1037 or p.get("post_id", 1037) != 1037:
                raise KnowledgeError("Community response crossed the exact approved question.")
            license_id = {"CC BY-SA 3.0": "cc_by_sa_3_0", "CC BY-SA 4.0": "cc_by_sa_4_0"}.get(
                p.get("content_license"), "unknown"
            )
            identifier = p.get("comment_id") or p.get("answer_id") or p.get("question_id")
            owner = p.get("owner", {})
            sections = html_sections(p.get("body", ""))
            if (
                license_id == "unknown"
                or not owner.get("display_name")
                or not identifier
                or not sections
            ):
                raise KnowledgeError("Missing per-item community license/author/identity.")
            result.append(
                item(
                    str(identifier),
                    p.get("title") or "General biology " + kind,
                    sections,
                    p.get("link")
                    or (
                        "https://biology.stackexchange.com/questions/1037#comment"
                        + str(identifier)
                        + "_1037"
                        if kind == "comments"
                        else "https://biology.stackexchange.com/a/" + str(identifier)
                    ),
                    license_id,
                    "Biology Stack Exchange contributors",
                    state="community_curation_held",
                    author=owner["display_name"],
                    author_url=owner.get("link"),
                    created_at=p["creation_date"],
                    revised_at=p.get("last_edit_date")
                    or (None if p.get("edited") else p["creation_date"]),
                    revision_timestamp_status="reported_last_edit"
                    if p.get("last_edit_date")
                    else "unknown_after_edit"
                    if p.get("edited")
                    else "creation_only",
                    references=re.findall(r'href="(https?://[^"<>]+)"', p.get("body", "")),
                    record_kind=kind,
                    parent_question=1037,
                    license_url="https://creativecommons.org/licenses/by-sa/"
                    + ("3.0/" if license_id.endswith("3_0") else "4.0/"),
                )
            )
        return result
    if kind == "chemical":
        if not chemical_release or not chemical_release.get("chembl_db_version"):
            raise KnowledgeError("Compound records require exact release attribution.")
        result = []
        for p in data.get("molecules", [])[:3]:
            if p.get("molecule_chembl_id") not in {"CHEMBL25", "CHEMBL112", "CHEMBL1201585"}:
                raise KnowledgeError("Unexpected chemical identity outside the pinned request.")
            names = [
                s["molecule_synonym"]
                for s in p.get("molecule_synonyms", [])
                if s.get("molecule_synonym")
            ]
            name = p.get("pref_name") or p["molecule_chembl_id"]
            result.append(
                item(
                    p["molecule_chembl_id"],
                    name,
                    [Section(heading="Chemical names only", text="\n".join([name, *names]))],
                    "https://www.ebi.ac.uk/chembl/explore/compound/" + p["molecule_chembl_id"],
                    "cc_by_sa_3_0",
                    "EMBL-EBI ChEMBL",
                    state="chemical_reference_only",
                    release=chemical_release["chembl_db_version"],
                    release_date=chemical_release.get("chembl_release_date"),
                    license_url="https://creativecommons.org/licenses/by-sa/3.0/",
                    attribution="ChEMBL data from https://www.ebi.ac.uk/chembl; version "
                    + chemical_release["chembl_db_version"],
                    medication_fields={
                        k: None
                        for k in (
                            "indian_brand",
                            "composition",
                            "strength",
                            "form",
                            "indication",
                            "adverse_effect",
                            "contraindication",
                            "interaction",
                        )
                    },
                    warning="Chemical identifiers/names are not clinically validated prescribing data.",
                )
            )
        return result
    return []
