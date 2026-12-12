"""Read-only source selection and offline destination policy."""

import ipaddress
import re
from urllib.parse import urlsplit

from ..registry import KnowledgeError, load_registry

# Exact retained item identities selected from the A3 registry and active A4 catalogue.
TOPIC_ITEMS = {
    "glaucoma": ("nei:glaucoma",),
    "maternal-health": ("nhm:maternal-health-cho-guidance-2022", "nhm:obstetric-hdu-icu-2016"),
    "hand-hygiene": ("who:hand-hygiene-community-2025",),
    "nursing-fundamentals": ("ncbi_bookshelf:nbk610445", "ncbi_bookshelf:nbk610445:ch1"),
    "patient-safety": ("who:patient-safety-rights-charter-2024",),
    "fixture-education": (),
}
EXACT_REPLAY = frozenset(item for items in TOPIC_ITEMS.values() for item in items)
RELEVANT = {
    "glaucoma": ("nei", "medlineplus_health_topics", "ncbi_bookshelf"),
    "maternal-health": ("nhm", "who", "mohfw", "ncvbdc"),
    "hand-hygiene": ("who", "ncvbdc", "mohfw"),
    "nursing-fundamentals": ("ncbi_bookshelf", "ahrq"),
    "patient-safety": ("who", "ahrq", "ncbi_bookshelf"),
    "fixture-education": (),
}
HELD_NOTES = {
    "mohfw": "retained_item_rights_unverified",
    "ahrq": "global_permission_unresolved",
    "niams": "unstable_reviewed_bytes",
}
_LICENSE = re.compile(r"(?:cc_by_[1-4]_0|cc0_1_0)")


def eligible_license(value):
    return bool(_LICENSE.fullmatch(value))


def capability(topic, language, jurisdiction):
    registry = load_registry()
    rows = []
    for name in RELEVANT[topic]:
        entry = registry.source(name)
        root = urlsplit(entry.official_url)
        rights = urlsplit(entry.policy_url)
        rows.append(
            {
                "source": entry.id,
                "publisher": entry.publisher,
                "official_url": entry.official_url,
                "official_hosts": sorted({root.hostname, rights.hostname}),
                "policy_url": entry.policy_url,
                "acquisition_method": entry.method,
                "formats": list(entry.formats),
                "publisher_jurisdiction": entry.jurisdiction,
                "requested_jurisdiction": jurisdiction,
                "local_language": "en",
                "requested_language": language,
                "registry_enabled": entry.enabled,
                "item_rights_required": True,
                "retained_reuse_terms": entry.reuse,
                "registry_license": entry.license_id,
                "last_registry_review": str(registry.policy_checked_on),
                "automatic_embedding_permission": False,
                "live_requests_authorized": 0,
                "disposition": HELD_NOTES.get(name, "retained_manifest_only")
                if entry.enabled
                else HELD_NOTES.get(name, "source_held"),
            }
        )
    return rows


def validate_destination(url, approved_url, *, addresses, peer, redirected=False):
    """Validate a trusted exact endpoint and the established connection's pinned peer."""
    try:
        parts = urlsplit(url)
        valid = (
            url == approved_url
            and parts.scheme == "https"
            and parts.hostname
            and not parts.username
            and not parts.password
            and not parts.fragment
            and parts.port in (None, 443)
            and not redirected
            and not any(ch.isspace() or ord(ch) < 32 for ch in url)
            and "\\" not in url
            and urlsplit(approved_url).netloc == parts.hostname
        )
        # Literal addresses, localhost and local-suffix names stay outside the endpoint model.
        host = parts.hostname or ""
        valid = (
            valid
            and bool(re.fullmatch(r"[a-z0-9][a-z0-9.-]+", host))
            and (
                "." in host
                and not host.endswith((".local", ".localhost", ".internal"))
                and any(char.isalpha() for char in host)
            )
        )
        candidates = {ipaddress.ip_address(address) for address in addresses}
        actual = ipaddress.ip_address(peer)
    except (ValueError, TypeError):
        raise KnowledgeError("The guarded endpoint is unavailable.") from None
    if (
        not valid
        or not candidates
        or actual not in candidates
        or any(
            not address.is_global
            or address.is_multicast
            or address.is_reserved
            or getattr(address, "ipv4_mapped", None) is not None
            for address in candidates
        )
    ):
        raise KnowledgeError("The guarded endpoint is unavailable.")
