"""Install the reviewed official Delhi hospital fact snapshot without network access."""

import argparse
from datetime import UTC, datetime

from ezcare_core.discovery.local_directory import install

REVIEWED_AT = int(datetime(2026, 12, 27, 5, 0, tzinfo=UTC).timestamp())
DELHI_HEALTH = "https://www.aangdaan.delhi.gov.in/site/hospitals/heart"


def listing(identity, name, address, agency, source, *, website=None, phone=None, aliases=()):
    facts = {"name": name, "address": address, "website": website, "phone": phone}
    return {
        **facts,
        "id": "delhi:" + identity,
        "kind": "hospital",
        "aliases": aliases,
        "sources": [
            {
                "id": identity,
                "url": source,
                "retrieved_at": REVIEWED_AT,
                "attribution": agency,
                "license": "Public facility facts only. Publisher content rights retained.",
                "license_url": source,
                "origin": "official",
            }
        ],
        "uncertainty": ["Confirm facility details directly before travelling."],
        "field_sources": {key: [identity] for key, value in facts.items() if value},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    args = parser.parse_args()
    rows = [
        listing(
            "rml",
            "Dr. Ram Manohar Lohia Hospital",
            "Baba Kharak Singh Marg, New Delhi 110001",
            "Government of NCT of Delhi, New Delhi District",
            "https://dmnewdelhi.delhi.gov.in/public-utility/ram-manohar-lohia-hospital/",
            aliases=("RML", "Connaught Place"),
        ),
        listing(
            "safdarjung",
            "VMMC and Safdarjung Hospital",
            "Ansari Nagar West, New Delhi 110029",
            "VMMC and Safdarjung Hospital, Ministry of Health and Family Welfare",
            "https://www.vmmc-sjh.mohfw.gov.in/contact-us",
            website="https://www.vmmc-sjh.mohfw.gov.in/contact-us",
            phone="011-26730000",
        ),
        listing(
            "aiims",
            "All India Institute of Medical Sciences",
            "Ansari Nagar, New Delhi 110029",
            "Government of NCT of Delhi, Health and Family Welfare Department",
            DELHI_HEALTH,
            aliases=("AIIMS",),
        ),
        listing(
            "sgrh",
            "Sir Ganga Ram Hospital",
            "Old Rajinder Nagar, New Delhi 110060",
            "Government of NCT of Delhi, Health and Family Welfare Department",
            DELHI_HEALTH,
            aliases=("SGRH",),
        ),
    ]
    print(f"Installed {install(args.authorization, rows)} source-backed Delhi hospital listings.")


if __name__ == "__main__":
    main()
