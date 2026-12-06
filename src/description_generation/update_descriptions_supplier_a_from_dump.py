"""Update supplier A descriptions from a database dump.

Writes to the ``dump_data``, ``hotels`` collections in MongoDB. Takes
its input from ``Properties Descriptions - Supplier A ids or desc not available
in dump.csv``.

This script changes data: it writes documents in MongoDB. Pass
``--apply`` to make the changes; without it the script reads, reports
what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_URI_PROD``,
``MONGO_URI_STAGING``, ``MYSQL_DATABASE``, ``MYSQL_HOST``,
``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import csv
import logging
import os
import sys
from pathlib import Path

import mysql
import pandas as pd
from pymongo import MongoClient

LOGGER = logging.getLogger("update-descriptions-supplier-a-from-dump")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def get_supplier_a_description(supplier_a_descriptions):
    description = ""
    try:
        if "headline" in supplier_a_descriptions:
            headline = "<p>" + supplier_a_descriptions["headline"] + "</p>"
            description = description + headline

        if "rooms" in supplier_a_descriptions:
            rooms = f"<p>{supplier_a_descriptions['rooms']}</p>"
            description = description + rooms

        if "business_amenities" in supplier_a_descriptions:
            business_amenities = (
                f"<p>{supplier_a_descriptions['business_amenities']}</p>"
            )
            description = description + business_amenities

        if "dining" in supplier_a_descriptions:
            dining = f"<p>{supplier_a_descriptions['dining']}</p>"
            description = description + dining

        if "amenities" in supplier_a_descriptions:
            amenities = f"<p>{supplier_a_descriptions['amenities']}</p>"
            description = description + amenities

        return description
    except Exception:
        return description


def update_mongo_stage_hotels_document(product_id, description, property_key):
    if APPLY:
        db_stage_cn.hotels.find_one_and_update(
            {"_id": int(product_id)},
            {"$set": {"description": description, "dynamic_description": description}},
        )


def update_mongo_prod_hotels_document(product_id, description, property_key):
    if APPLY:
        db_prod.hotels.find_one_and_update(
            {"_id": int(product_id)},
            {"$set": {"description": description, "dynamic_description": description}},
        )


def mysql_prod_db(product_id, description, property_key):
    platform_db_connection = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = platform_db_connection.cursor()

    query = "UPDATE fc_product SET description = %s WHERE id = %s"
    if APPLY:
        cursor.execute(query, (description, str(product_id)))

    query = "UPDATE fc_product SET dynamic_description = %s WHERE id = %s"
    if APPLY:
        cursor.execute(query, (description, str(product_id)))

    platform_db_connection.commit()
    cursor.close()
    platform_db_connection.close()


def mysql_stage_db(product_id, description, property_key):
    platform_stage_db_connection = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = platform_stage_db_connection.cursor()

    query = "UPDATE fc_product SET description = %s WHERE id = %s"
    if APPLY:
        cursor.execute(query, (description, str(product_id)))

    query = "UPDATE fc_product SET dynamic_description = %s WHERE id = %s"
    if APPLY:
        cursor.execute(query, (description, str(product_id)))

    platform_stage_db_connection.commit()
    cursor.close()
    platform_stage_db_connection.close()


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path(
            "Properties Descriptions - Supplier A ids or desc not available in dump.csv"
        ),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("final_sheet.csv"),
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

    # Declared global because the functions above read these names.
    global db_prod, db_stage_cn

    # Connect to MongoDB
    # Two complete URIs, read whole from the environment. These were
    # assembled here from a username, a password and a host; a redaction
    # pass left the host as a placeholder and made the two strings
    # identical, so neither could connect and both pointed at the same
    # place. A full URI per environment keeps no host or user in source.
    CONNECTION_STRING_PROD = os.environ["MONGO_URI_PROD"]
    CONNECTION_STRING_STAGE = os.environ["MONGO_URI_STAGING"]
    client_prod = MongoClient(CONNECTION_STRING_PROD)
    client_stage = MongoClient(CONNECTION_STRING_STAGE)
    db_prod = client_prod[
        "travelplatform"
    ]  # Replace 'mydatabase' with your database name
    db_stage_cn = client_stage["travelplatform"]
    db_stage = client_stage[
        "supplier_a_integration"
    ]  # Replace 'mydatabase' with your database name
    df = pd.read_csv(
        args.input,
        encoding="utf-8",
    )
    for index, row in df.iterrows():
        document_id = row["id"]
        source_product_id = row["source_product_id"]
        property_key = row["property_key"]
        LOGGER.info("%s %s", document_id, source_product_id)
        property_exist_in_dump = False
        for supplier_a_doc in db_stage.dump_data.find(
            {"property_id": str(source_product_id)}
        ):
            property_exist_in_dump = True
            try:
                description = get_supplier_a_description(supplier_a_doc["descriptions"])
                if description == "":
                    with open(args.output, "a", encoding="utf8", newline="") as file:
                        writer = csv.writer(file)
                        writer.writerow([document_id, source_product_id, property_key])
                update_mongo_stage_hotels_document(
                    document_id, description, property_key
                )
                update_mongo_prod_hotels_document(
                    document_id, description, property_key
                )
                mysql_prod_db(document_id, description, property_key)
                mysql_stage_db(document_id, description, property_key)
            except Exception:
                with open(args.output, "a", encoding="utf8", newline="") as file:
                    writer = csv.writer(file)
                    writer.writerow([document_id, source_product_id, property_key])
        if property_exist_in_dump:
            continue
        else:
            with open(args.output, "a", encoding="utf8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow([document_id, source_product_id, property_key])

    return 0


if __name__ == "__main__":
    sys.exit(main())
