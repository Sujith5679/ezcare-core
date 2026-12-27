"""Stage one checksummed owner-downloaded publisher export offline."""

import argparse
import json

from ezcare_core.pre_v07.manual import import_book
from ezcare_core.pre_v07.manual_pdf import EDITIONS, import_pdf

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("folder", nargs="?")
    source.add_argument("--bookshelf-pdf", choices=EDITIONS)
    args = parser.parse_args()
    print(
        json.dumps(
            import_pdf(args.bookshelf_pdf) if args.bookshelf_pdf else import_book(args.folder)
        )
    )
