"""Update guest rating adjective.

Writes to the ``hotels_release_28_sep``,
``vacation_rentals_release_28_sep`` collections in MongoDB.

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

import mysql.connector
import pymongo

LOGGER = logging.getLogger("update-guest-rating-adjective")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def update_mongo_vrs_document(id, grs_adjective_new):
    if APPLY:
        mydb.vacation_rentals_release_28_sep.find_one_and_update(
            {"_id": id}, {"$set": {"grs_adjective_new": grs_adjective_new}}
        )


def update_mongo_hotels_document(id, grs_adjective_new):
    if APPLY:
        mydb.hotels_release_28_sep.find_one_and_update(
            {"_id": id}, {"$set": {"grs_adjective_new": grs_adjective_new}}
        )


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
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
    global mydb

    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mydb = myclient["travelplatform"]
    dblist = myclient.list_database_names()
    if "travelplatform" in dblist:
        LOGGER.info("The database exists.")
    mysqlproddb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mycursor = mysqlproddb.cursor()
    mysqlstagdb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mystagcursor = mysqlstagdb.cursor()
    select_query = "SELECT id, grs_new FROM fc_product;"
    mycursor.execute(select_query)
    results = mycursor.fetchall()
    for iterate in results:
        try:
            id = int(iterate[0])
            LOGGER.info(id)
            grs_new = float(iterate[1])
            LOGGER.info(grs_new)

            ### GRS wording

            if grs_new >= 0 and grs_new <= 2.9:
                continue
            elif grs_new >= 3 and grs_new <= 5.9:
                grs_adjective_new = "Poor"
            elif grs_new >= 6 and grs_new <= 6.9:
                grs_adjective_new = "Average"
            elif grs_new >= 7 and grs_new <= 7.9:
                grs_adjective_new = "Good"
            elif grs_new >= 8 and grs_new <= 8.4:
                grs_adjective_new = "Very Good"
            elif grs_new >= 8.5 and grs_new <= 8.9:
                grs_adjective_new = "Superb"
            elif grs_new >= 9.0 and grs_new <= 9.5:
                grs_adjective_new = "Excellent"
            elif grs_new >= 9.6 and grs_new <= 10.0:
                grs_adjective_new = "Exceptional"

            LOGGER.info(grs_adjective_new)

            ### GRS update on production
            update_query_production = (
                "UPDATE fc_product SET grs_adjective_new = "
                + '"'
                + str(grs_adjective_new)
                + '"'
                + " WHERE id = "
                + str(id)
                + ";"
            )
            LOGGER.info(update_query_production)
            LOGGER.info("-----------")
            if APPLY:
                mycursor.execute(update_query_production)
            mysqlproddb.commit()

            ### GRS update on staging

            update_query_staging = (
                "UPDATE fc_product SET grs_adjective_new = "
                + '"'
                + str(grs_adjective_new)
                + '"'
                + " WHERE id = "
                + str(id)
                + ";"
            )
            LOGGER.info(update_query_staging)
            LOGGER.info("-----------")
            if APPLY:
                mystagcursor.execute(update_query_staging)
            mysqlstagdb.commit()

            ### GRS update on mongo

            update_mongo_hotels_document(id, grs_adjective_new)
            update_mongo_vrs_document(id, grs_adjective_new)

        except Exception:
            LOGGER.exception("skipping record after an unexpected error")
            continue

    return 0


if __name__ == "__main__":
    sys.exit(main())
