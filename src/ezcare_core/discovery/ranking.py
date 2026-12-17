"""Deterministic preference matching, not clinical suitability or popularity."""

import math
import re

from .contracts import RankedListing


def distance(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(min(1, math.sqrt(h)))


def normalize(value):
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())


def deduplicate(rows):
    groups = []
    for row in rows[:104]:
        same = None
        for i, old in enumerate(groups):
            located = all(
                v is not None for v in (old.latitude, old.longitude, row.latitude, row.longitude)
            )
            near = (
                located
                and distance((old.latitude, old.longitude), (row.latitude, row.longitude)) <= 0.075
            )
            identity = normalize(old.name) == normalize(row.name) and row.kind == old.kind
            shared_contact = old.phone and normalize(old.phone) == normalize(row.phone)
            shared_address = old.address and normalize(old.address) == normalize(row.address)
            if (
                row.id == old.id
                or identity
                and (near or not located and (shared_contact or shared_address))
            ):
                same = i
                break
        if same is None:
            groups.append(row)
            continue
        old = groups[same]
        values = old.model_dump()
        fields = dict(old.field_sources)
        conflicts = set(old.conflicts) | set(row.conflicts)
        for field in (
            "address",
            "phone",
            "website",
            "specialties",
            "languages",
            "consultation_fee_inr",
            "wheelchair",
        ):
            a, b = getattr(old, field), getattr(row, field)
            if a not in (None, ()) and b not in (None, ()) and a != b:
                conflicts.add(field)
                values[field] = () if isinstance(a, tuple) else None
            elif a in (None, ()) and field not in conflicts and b not in (None, ()):
                values[field] = b
            fields[field] = tuple(
                dict.fromkeys((*fields.get(field, ()), *row.field_sources.get(field, ())))
            )
        # Keep a coherent coordinate pair from one source; nearby node/way centres are approximate.
        if old.latitude is None and row.latitude is not None:
            values.update(latitude=row.latitude, longitude=row.longitude)
            fields.update(
                latitude=row.field_sources.get("latitude", ()),
                longitude=row.field_sources.get("longitude", ()),
            )
        values.update(
            aliases=tuple(dict.fromkeys((*old.aliases, row.id, *row.aliases))),
            sources=tuple({s.id: s for s in (*old.sources, *row.sources)}.values())[:4],
            field_sources=fields,
            conflicts=tuple(sorted(conflicts)),
            uncertainty=tuple(
                dict.fromkeys(
                    (
                        *old.uncertainty,
                        *row.uncertainty,
                        "Duplicate source listings grouped; conflicts remain unknown.",
                    )
                )
            ),
        )
        # At most four sources; do not merge away provenance when the group is full.
        if len({s.id for s in (*old.sources, *row.sources)}) <= 4:
            groups[same] = type(old).model_validate(values)
    return groups


def rank(rows, preferences):
    origin = preferences.coordinates()
    ranked, excluded = [], 0
    for row in deduplicate(rows):
        if row.kind not in preferences.kinds:
            continue
        d = (
            distance(origin, (row.latitude, row.longitude))
            if row.latitude is not None and row.longitude is not None
            else None
        )
        if d is not None and d > preferences.radius_km:
            excluded += 1
            continue
        reasons, unknown, matches = [], [], 0
        rejected = False
        checks = (
            ("specialty", preferences.specialty, row.specialties),
            ("language", preferences.language, row.languages),
        )
        for field, wanted, known in checks:
            if wanted is None:
                continue
            if not known:
                unknown.append(field)
            elif wanted in known:
                reasons.append(f"Source lists requested {field}: {wanted}.")
                matches += 1
            else:
                rejected = True
        if preferences.budget_inr is not None:
            if row.consultation_fee_inr is None:
                unknown.append("consultation fee")
            elif row.consultation_fee_inr <= preferences.budget_inr:
                reasons.append(
                    "Reported consultation fee is within your INR limit; confirm current charges."
                )
                matches += 1
            else:
                rejected = True
        if preferences.wheelchair:
            if row.wheelchair is None or row.wheelchair == "limited":
                unknown.append("wheelchair access")
            elif row.wheelchair == "yes":
                reasons.append(
                    "Source reports wheelchair access; confirm specific accessibility needs."
                )
                matches += 1
            else:
                rejected = True
        if rejected:
            excluded += 1
            continue
        preferred = row.kind == "doctor" and preferences.preferred_id in (row.id, *row.aliases)
        if preferred:
            reasons.insert(0, "Your preferred eligible doctor/practice listing is first.")
        if d is None:
            unknown.append("coordinates/distance")
            reasons.append(
                "Distance unknown: this official-area alternative is not confirmed within your radius."
            )
        else:
            reasons.append(
                f"Approximately {d:.2f} km straight-line from your selected public search centre; not travel distance."
            )
        for field in ("address", "phone", "website"):
            if getattr(row, field) is None:
                unknown.append(field)
        unknown.extend(("credentials", "ratings", "appointment availability", *row.conflicts))
        if unknown:
            reasons.append(
                "Missing/conflicting information is unknown, not a match or a clinical recommendation."
            )
        card = RankedListing(
            listing=row,
            distance_km=round(d, 3) if d is not None else None,
            reasons=tuple(reasons),
            unknown=tuple(dict.fromkeys(unknown)),
            preferred=preferred,
            directions_url=f"https://www.openstreetmap.org/directions?to={row.latitude}%2C{row.longitude}"
            if d is not None
            else None,
        )
        ranked.append(
            (
                (
                    not preferred,
                    d is None,
                    -matches,
                    len(unknown),
                    d if d is not None else float("inf"),
                    row.id,
                ),
                card,
            )
        )
    ranked.sort(key=lambda item: item[0])
    return tuple(card for _, card in ranked[:8]), excluded
