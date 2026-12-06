"""Check duplicate exists.

Takes its input from ``total_properties.csv``.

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

LOGGER = logging.getLogger("check-duplicate-exists")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("total_properties.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--unique",
        type=Path,
        default=Path("unique.csv"),
        help="output CSV: unique (default: %(default)s)",
    )
    parser.add_argument(
        "--unique-not",
        type=Path,
        default=Path("unique_not.csv"),
        help="output CSV: unique not (default: %(default)s)",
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
    cursor = mysql_conn.cursor()
    # Prepare output CSV
    output_file = args.unique
    output_file_2 = args.unique_not
    write_header = not os.path.exists(output_file)
    # Iterate through the rows in the DataFrame
    for index, row in df.iterrows():
        product_id = row["id"]
        property_key = row["property_key"]

        # Prepare the SQL query
        query = """
        SELECT 
            COUNT(id)
        FROM 
            fc_product 
        WHERE
           property_key = %s
        """

        try:
            # Execute the query
            cursor.execute(query, (property_key,))
            records = cursor.fetchall()

            LOGGER.info("Executed Query: %s", query)
            LOGGER.info("Records: %s", records)

            count = records[0][0]

            if count > 1:
                # Write result to output CSV
                with open(output_file_2, "a", encoding="utf-8", newline="") as file:
                    writer = csv.writer(file)
                    if write_header:
                        writer.writerow(["id", "property_key"])
                        write_header = False
                    writer.writerow([product_id, property_key])

            else:
                # Write result to output CSV
                with open(output_file, "a", encoding="utf-8", newline="") as file:
                    writer = csv.writer(file)
                    if write_header:
                        writer.writerow(["id", "property_key"])
                        write_header = False
                    writer.writerow([product_id, property_key])

        except Exception as e:
            LOGGER.info(
                "Error processing row %s (product_id=%s): %s", index, product_id, e
            )
    # Cleanup
    cursor.close()
    mysql_conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
