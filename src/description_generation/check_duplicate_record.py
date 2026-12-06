"""Check duplicate record.

Takes its input from ``properties_without_descriptions.csv``.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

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

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("check-duplicate-record")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("properties_without_descriptions.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("properties_without_descriptions_2.csv"),
        help="CSV this writes to (default: %(default)s)",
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

    # Load the CSV file
    df = pd.read_csv(args.input, encoding="utf-8")
    # Database connection
    mysql_conn = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    # Create a cursor object
    cursor = mysql_conn.cursor(dictionary=False)
    # Iterate through the rows in the DataFrame
    for index, row in df.iterrows():
        property_key = row["property_key"]

        # Prepare the SQL query
        query = """
        SELECT 
            id, 
            source_product_id, 
            import_source_id, 
            description
        FROM 
            fc_product 
        WHERE
        (import_source_id = 36
        OR import_source_id = 35)
        AND property_key = %s"""

        # Execute the query and fetch results
        cursor.execute(query, (property_key,))
        records = cursor.fetchall()
        LOGGER.info(records)
        LOGGER.info(len(records))
        if len(records) > 0:
            continue
        else:
            with open(
                args.output,
                "a",
                encoding="utf8",
                newline="",
            ) as file:
                writer = csv.writer(file)
                writer.writerow([row["id"], row["property_key"], row["multiunit_type"]])
    # Close the cursor and connection
    cursor.close()
    mysql_conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
