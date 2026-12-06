"""Set one property's description in MongoDB.

Writes ``description`` and ``dynamic_description`` on a single hotel
document, which is how a bad or missing description was corrected by hand
once the generator had produced a replacement.

The property id and the replacement text are both arguments. The
original embedded them: a production ``_id`` and 2,300 characters of one
named hotel's marketing copy, pasted in as a literal. That made the
script a single-use artefact, published a third party's copy, and meant
running it at all rewrote that one document.

This script changes data: it writes a document in MongoDB. Pass
``--apply`` to make the change; without it the script reports what it
would write and exits.

Configuration comes from the environment: ``MONGO_URI``. See
``.env.example``.

Exit code 0 on success, 1 if the property was not found.
"""

import argparse
import logging
import os
import sys
from pathlib import Path

from pymongo import MongoClient

LOGGER = logging.getLogger("update-one-description")

DATABASE = "travelplatform"
COLLECTION = "hotels"


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--property-id",
        type=int,
        required=True,
        help="_id of the hotel document to update",
    )
    parser.add_argument(
        "--description-file",
        type=Path,
        required=True,
        help="file holding the replacement description, read as UTF-8",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write the change; without this the script only reports",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="log every record",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    description = args.description_file.read_text(encoding="utf-8").strip()
    if not description:
        LOGGER.error("%s is empty", args.description_file)
        return 1

    client = MongoClient(os.environ["MONGO_URI"])
    collection = client[DATABASE][COLLECTION]

    existing = collection.find_one({"_id": args.property_id}, {"description": 1})
    if existing is None:
        LOGGER.error("no %s document with _id %s", COLLECTION, args.property_id)
        return 1

    LOGGER.info(
        "property %s: description %s characters -> %s characters",
        args.property_id,
        len(existing.get("description") or ""),
        len(description),
    )

    if not args.apply:
        LOGGER.info("dry run; pass --apply to write the change")
        return 0

    result = collection.update_one(
        {"_id": args.property_id},
        {
            "$set": {
                "description": description,
                "dynamic_description": description,
            }
        },
    )
    LOGGER.info("Matched %s, Modified %s", result.matched_count, result.modified_count)

    return 0


if __name__ == "__main__":
    sys.exit(main())
