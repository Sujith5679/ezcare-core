"""Stage one checksummed owner-downloaded publisher export offline."""

import argparse
import json

from ezcare_core.pre_v07.manual import import_book

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    print(json.dumps(import_book(parser.parse_args().folder)))
