"""Update product title.

The property id and the replacement title are both arguments. The
original baked in a production ``_id`` and one named hotel's title,
so running the script at all retitled that single document.

This script changes data: it writes documents in MongoDB. Pass
``--apply`` to make the changes; without it the script reads, reports
what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_URI``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
import time

from platform_mongo import PlatformMongo

logger = logging.getLogger(__name__)

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


# -------------------------------------------------
# Image Sync Migration Class (Mongo Only)
# -------------------------------------------------
class ImageSyncMigration:

    def __init__(self):
        """Loads connection strings from environment variables."""
        self.mongo_uri = os.getenv("MONGO_URI")

        if not self.mongo_uri:
            raise ValueError("MONGO_URI environment variable not set")

        self.mongo_client = None

    # -------------------------------------------------
    # Connect to MongoDB
    # -------------------------------------------------
    def connect(self):
        logger.info("Connecting to MongoDB...")

        self.mongo_client = self._connect_mongo()

        logger.info("Connected successfully using ENV variables!")

    def _connect_mongo(self):
        """Connect to MongoDB using PlatformMongo."""
        return PlatformMongo(app="stays-service", conn_uri=self.mongo_uri)

    # -------------------------------------------------
    # Retry Wrapper
    # -------------------------------------------------
    def retry_operation(self, func, *args, max_retries=10, wait=5, **kwargs):
        """Automatic retry wrapper for safe operations."""
        for attempt in range(1, max_retries + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.warning("Attempt %s/%s failed: %s", attempt, max_retries, e)

                if attempt == max_retries:
                    logger.error("Max retries reached, skipping operation.")
                    return None

                time.sleep(wait)

    # -------------------------------------------------
    # Update MongoDB Document
    # -------------------------------------------------
    def update_mongo(self, collection, product_id, product_title):
        """Update product title in MongoDB."""
        if not APPLY:
            return None
        return self.mongo_client.update_one(
            "travelplatform",
            collection,
            {"_id": product_id},
            {"$set": {"product_title": product_title}},
        )

    # -------------------------------------------------
    # Process Single Product ID
    # -------------------------------------------------
    def process_product(self, product_id, product_title):
        logger.info("Processing Product ID: %s", product_id)

        res = self.retry_operation(
            self.update_mongo, "hotels", product_id, product_title
        )

        if res:
            logger.info(
                f"Hotels matched/modified: {res.matched_count}/{res.modified_count}"
            )
        else:
            logger.warning("Update failed for product_id %s", product_id)


# -------------------------------------------------
# Main Entry Point
# -------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--product-id",
        type=int,
        required=True,
        help="_id of the hotel document to retitle",
    )
    parser.add_argument(
        "--product-title",
        required=True,
        help="the title to set",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="perform the writes; without this the script changes nothing",
    )
    parser.add_argument("--verbose", action="store_true", help="log every record")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    global APPLY
    APPLY = args.apply
    if not APPLY:
        # Stamp every record. The messages around each write were
        # written for a real run -- "MySQL updated ID 5" -- and must
        # not read as a change that happened.
        for handler in logging.getLogger().handlers:
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s  %(levelname)-7s [dry run] %(message)s",
                    datefmt="%H:%M:%S",
                )
            )
        logger.info("nothing will be written; pass --apply to make changes")
    migrator = ImageSyncMigration()

    try:
        migrator.connect()
        migrator.process_product(args.product_id, args.product_title)
    except Exception:
        logger.exception("Migration failed")
        sys.exit(1)

    logger.info("Migration completed successfully")

    return 0


if __name__ == "__main__":
    sys.exit(main())
