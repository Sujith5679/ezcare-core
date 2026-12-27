"""Activate reviewed public institution facts from the approved regional sources."""

import argparse

from prepare_workspace_directory import listing

from ezcare_core.discovery.regional_directory import install

BENGALURU = "https://bengaluruurban.nic.in/en/public-utility-category/hospitals/"
CHENNAI = "https://mmc.tn.gov.in/en/aboutus/citizen-charter/"
VELLORE = "https://vellore.nic.in/public-utility/"


def public_fact(city, identity, name, address, agency, source, **contact):
    row = listing(identity, name, address, agency, source, **contact)
    row["id"] = f"{city}:{identity}"
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    args = parser.parse_args()
    data = {
        "bengaluru": [
            public_fact(
                "bengaluru",
                "bowring",
                "Bowring Hospital",
                "Lady Curzon Road, Shivaji Nagar, Bengaluru 560001",
                "Bengaluru Urban District",
                BENGALURU,
                phone="080-25591362",
            ),
            public_fact(
                "bengaluru",
                "baptist",
                "Bangalore Baptist Hospital",
                "Bellary Road, Hebbal, Bengaluru 560024",
                "Bengaluru Urban District",
                BENGALURU,
                phone="080-23330323",
            ),
            public_fact(
                "bengaluru",
                "jayadeva",
                "Jayadeva Institute of Cardiology",
                "Bannerghatta Main Road, Jayanagar 9th Block, Bengaluru 560069",
                "Bengaluru Urban District",
                BENGALURU,
                phone="080-26534600",
            ),
        ],
        "chennai": [
            public_fact(
                "chennai",
                "rgggh",
                "Rajiv Gandhi Government General Hospital",
                "E.V.R. Periyar Salai, Park Town, Chennai 600003",
                "Madras Medical College",
                CHENNAI,
                phone="044-25305112",
            ),
            public_fact(
                "chennai",
                "egmore-ich",
                "Institute of Child Health and Hospital for Children",
                "Rina Mandal Road, Egmore, Chennai 600008",
                "Madras Medical College",
                CHENNAI,
                phone="044-28192138",
            ),
        ],
        "vellore": [
            public_fact(
                "vellore",
                "government-hospital",
                "Government Hospital, Vellore",
                "Vellore 632001",
                "Vellore District",
                VELLORE + "government-hospital-vellore/",
                phone="0416-2221973",
            ),
            public_fact(
                "vellore",
                "government-medical-college",
                "Government Vellore Medical College",
                "Adukamparai, Vellore 632011",
                "Vellore District",
                VELLORE + "government-vellore-medical-college/",
                phone="0416-2260900",
                website="https://www.vmcvlr.tn.gov.in/",
            ),
        ],
    }
    install(args.authorization, data)
    print({city: len(rows) for city, rows in data.items()})


if __name__ == "__main__":
    main()
