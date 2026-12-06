"""Replace descriptions multithreaded supplier a.

Takes its input from ``supplier_a_description.csv``. Work is spread across a
pool of workers.

This script changes data: it writes documents in MongoDB. Pass
``--apply`` to make the changes; without it the script reads, reports
what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_URI``,
``MYSQL_DATABASE``, ``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import concurrent.futures
import logging
import os
import sys
from pathlib import Path

import mysql.connector
import pandas as pd
import pymongo

LOGGER = logging.getLogger("replace-descriptions-multithreaded-supplier-a")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def replace_data(product_id, target_product_id, field_value):

    # MongoDB Setup
    mongo_client = pymongo.MongoClient(os.environ["MONGO_URI"])
    mongo_db = mongo_client["travelplatform"]
    hotels_collection = mongo_db["hotels"]
    vacation_rentals_collection = mongo_db["vacation_rentals"]

    # MySQL Setup
    mysql_conn = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mysql_conn.cursor()

    # Update MySQL
    mysql_update_query = """
    UPDATE fc_product
    SET description = %s,
    dynamic_description = %s
    WHERE id = %s
    """
    if APPLY:
        cursor.execute(
            mysql_update_query, (field_value, field_value, target_product_id)
        )
    mysql_conn.commit()

    # Update MongoDB (Hotels and Vacation Rentals)
    update_query = {"_id": target_product_id}
    update_value = {
        "$set": {"description": field_value, "dynamic_description": field_value}
    }

    if APPLY:
        hotels_collection.update_one(update_query, update_value)
        vacation_rentals_collection.update_one(update_query, update_value)

    # Close MySQL Connection
    cursor.close()
    mysql_conn.close()

    LOGGER.info(
        "Data updated successfully in MySQL and MongoDB, and logged in version history."
    )


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("supplier_a_description.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="perform the writes; without this the script changes nothing",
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
        LOGGER.info("nothing will be written; pass --apply to make changes")

    df = pd.read_csv(args.input, low_memory=False)
    # Replace NaN with empty strings
    df.fillna("", inplace=True)
    for index, row in df.iterrows():
        with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
            LOGGER.info("%s %s", int(row["source_id"]), int(row["target_id"]))
            mysql_conn = mysql.connector.connect(
                host=os.environ["MYSQL_HOST"],
                user=os.environ["MYSQL_USER"],
                password=os.environ["MYSQL_PASSWORD"],
                database=os.environ["MYSQL_DATABASE"],
            )
            cursor = mysql_conn.cursor()
            query = (
                "SELECT description FROM fc_product WHERE id = "
                + str(row["source_id"])
                + ";"
            )

            # Execute the query and fetch results
            try:
                cursor.execute(query)
                records = cursor.fetchall()
                description = records[0][0]
            except Exception:
                LOGGER.exception("skipping record after an unexpected error")
                continue

            pool.submit(
                replace_data,
                product_id=int(row["source_id"]),
                target_product_id=int(row["target_id"]),
                field_value=description,
            )

    return 0


if __name__ == "__main__":
    sys.exit(main())
