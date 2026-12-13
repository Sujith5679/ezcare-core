"""Finite exact licence identities; unknown or compound declarations never grant reuse."""

from ..documents import clean

ALIASES = {
    "cc_by_4_0": (
        "CC BY 4.0",
        "Creative Commons Attribution 4.0 International",
        "Creative Commons Attribution 4.0 International Licence",
        "Creative Commons Attribution 4.0 International License",
        "https://creativecommons.org/licenses/by/4.0/",
        "https://creativecommons.org/licenses/by/4.0",
    ),
    "cc_by_nc_4_0": ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
    "cc_by_nd_4_0": ("CC BY-ND 4.0", "https://creativecommons.org/licenses/by-nd/4.0/"),
    "cc_by_nc_nd_4_0": (
        "CC BY-NC-ND 4.0",
        "Copyright (CC) BY-NC-ND unless marked otherwise",
        "https://creativecommons.org/licenses/by-nc-nd/4.0/",
    ),
    "cc0_1_0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
    "all_rights_reserved": ("All rights reserved",),
}
EXACT = {
    clean(alias).casefold(): identity for identity, aliases in ALIASES.items() for alias in aliases
}


def identify(declarations):
    values = [
        clean(value).casefold()
        for value in declarations
        if isinstance(value, str) and value.strip()
    ]
    identities = {EXACT[value] for value in values if value in EXACT}
    if not values:
        return None, "no_item_declaration"
    if len(identities) > 1:
        return None, "conflicting_item_declarations"
    if any(value not in EXACT for value in values):
        return None, "unrecognized_item_terms"
    return next(iter(identities)), "exact_item_declaration"
