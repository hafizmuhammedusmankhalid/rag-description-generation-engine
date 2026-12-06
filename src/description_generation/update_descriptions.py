"""Write the generated descriptions back to MySQL and MongoDB.

Reads from the ``fc_product`` table in MySQL. Writes its results to
``null_descriptions.csv``.

This script changes data: it writes rows in MySQL and documents in
MongoDB. Pass ``--apply`` to make the changes; without it the script
reads, reports what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_URI``, ``MYSQL_HOST``,
``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import ast
import csv
import logging
import os
import sys
from pathlib import Path

import mysql.connector
import pandas as pd
import pymongo

LOGGER = logging.getLogger("update-descriptions")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("duplicates_with_not_same_descriptions.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("null_descriptions.csv"),
        help="CSV this writes to (default: %(default)s)",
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

    # === MongoDB Connection ===
    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mongodb = myclient["travelplatform"]
    hotels_collection = mongodb["hotels"]
    vacation_collection = mongodb["vacation_rentals"]
    # === MySQL Connection ===
    db_config = {
        "host": os.environ["MYSQL_HOST"],
        "user": os.environ["MYSQL_USER"],
        "password": os.environ["MYSQL_PASSWORD"],
        "database": os.environ["MYSQL_DATABASE"],
    }
    mysql_conn = mysql.connector.connect(**db_config)
    mysql_cursor = mysql_conn.cursor(dictionary=True)
    # === Input CSV ===
    input_csv = args.input
    df = pd.read_csv(input_csv)
    # === Output CSV for null descriptions ===
    null_rows = []
    # === Processing ===
    for idx, row in df.iterrows():
        csv_id = str(row["csv_id"]).strip()
        import_source_id = row["import_source_id"]
        # Convert 'ids' safely into a list
        try:
            ids = ast.literal_eval(str(row["ids"]))
        except Exception:
            ids = str(row["ids"]).split(",")

        # Normalize all to strings (important for comparison)
        ids = [str(i).strip() for i in ids if str(i).strip()]

        if not ids:
            continue

        # === Step 1: Fetch description using csv_id ===
        mysql_cursor.execute(
            "SELECT description FROM fc_product WHERE id = %s", (csv_id,)
        )
        result = mysql_cursor.fetchone()

        if not result:
            continue
        description = result.get("description")
        # === Step 2: If description is NULL or empty — log and skip ===
        if description is None or str(description).strip() == "":
            null_rows.append(
                {"csv_id": csv_id, "import_source_id": import_source_id, "ids": ids}
            )
            continue

        # === Step 3: Remove csv_id (string-safe) from ids list ===
        ids_before = len(ids)
        ids = [i for i in ids if str(i) != str(csv_id)]
        ids_after = len(ids)

        if ids_before == ids_after:
            LOGGER.info("csv_id %s not found in ids list for row %s", csv_id, idx)

        # === Step 4: Update all remaining ids ===
        for prod_id in ids:
            # Update in MySQL
            if APPLY:
                mysql_cursor.execute(
                    """
                    UPDATE fc_product
                    SET description = %s, dynamic_description = %s
                    WHERE id = %s
                """,
                    (description, description, prod_id),
                )
            mysql_conn.commit()

            # Try to cast ID to int for Mongo queries
            try:
                prod_int = int(prod_id)
            except ValueError:
                prod_int = prod_id

            # Update in MongoDB (both collections)
            if APPLY:
                hotels_collection.update_many(
                    {"prod_id": prod_int},
                    {
                        "$set": {
                            "description": description,
                            "dynamic_description": description,
                        }
                    },
                )

                vacation_collection.update_many(
                    {"prod_id": prod_int},
                    {
                        "$set": {
                            "description": description,
                            "dynamic_description": description,
                        }
                    },
                )
    # === Step 5: Write null descriptions CSV ===
    if null_rows:
        null_df = pd.DataFrame(null_rows)
        null_df.to_csv(args.output, index=False, quoting=csv.QUOTE_ALL)
    # === Cleanup ===
    mysql_cursor.close()
    mysql_conn.close()
    myclient.close()
    LOGGER.info(
        "Script completed successfully. Null descriptions saved to"
        " null_descriptions.csv"
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
