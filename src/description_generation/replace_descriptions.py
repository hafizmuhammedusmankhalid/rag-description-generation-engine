"""Replace descriptions.

Takes its input from ``supplier_a_final_sheet.csv``.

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
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import mysql.connector
import pandas as pd
import pymongo

LOGGER = logging.getLogger("replace-descriptions")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def replace_data(
    product_id,
    source_product_id,
    import_source_id,
    target_product_id,
    target_source_product_id,
    target_import_source_id,
    field_name,
    field_value,
    previous_value,
    change_reason,
):

    # MongoDB Setup
    mongo_client = pymongo.MongoClient(os.environ["MONGO_URI"])
    mongo_db = mongo_client["travelplatform"]
    hotels_collection = mongo_db["hotels"]
    vacation_rentals_collection = mongo_db["vacation_rentals"]
    version_history_collection = mongo_db["version_history"]

    # MySQL Setup
    mysql_conn = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mysql_conn.cursor()

    # Update MySQL
    mysql_update_query = f"""
    UPDATE fc_product
    SET {field_name} = %s
    WHERE id = %s
    """
    if APPLY:
        cursor.execute(mysql_update_query, (field_value, target_product_id))
    mysql_conn.commit()

    # Update MongoDB (Hotels and Vacation Rentals)
    update_query = {"_id": target_product_id}
    update_value = {"$set": {field_name: field_value}}

    if APPLY:
        hotels_collection.update_one(update_query, update_value)
        vacation_rentals_collection.update_one(update_query, update_value)

    # Save in Version History with `updated_at`
    version_history_data = {
        "product_id": product_id,
        "source_product_id": source_product_id,
        "import_source_id": import_source_id,
        "target_product_id": target_product_id,
        "target_source_product_id": target_source_product_id,
        "target_import_source_id": target_import_source_id,
        "field_name": field_name,
        "field_value": field_value,
        "previous_value": previous_value,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
        "change_reason": change_reason,
    }
    if APPLY:
        version_history_collection.insert_one(version_history_data)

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
        default=Path("supplier_a_final_sheet.csv"),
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

    df = pd.read_csv(args.input, encoding="utf-8")
    # Replace NaN with empty strings
    df.fillna("", inplace=True)
    for index, row in df.iterrows():
        LOGGER.info("%s %s", int(row["product_id"]), int(row["target_product_id"]))
        replace_data(
            product_id=int(row["product_id"]),
            source_product_id=row["source_product_id"],
            import_source_id=row["import_source_id"],
            target_product_id=int(row["target_product_id"]),
            target_source_product_id=(
                row["target_source_product_id"]
                if row["target_source_product_id"]
                else ""
            ),
            target_import_source_id=row["target_import_source_id"],
            field_name="description",
            field_value=row["field_value"],
            previous_value=row["previous_value"],
            change_reason="CP-6698",
        )

        replace_data(
            product_id=int(row["product_id"]),
            source_product_id=row["source_product_id"],
            import_source_id=row["import_source_id"],
            target_product_id=int(row["target_product_id"]),
            target_source_product_id=(
                row["target_source_product_id"]
                if row["target_source_product_id"]
                else ""
            ),
            target_import_source_id=row["target_import_source_id"],
            field_name="dynamic_description",
            field_value=row["field_value"],
            previous_value=row["previous_value"],
            change_reason="CP-6698",
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
