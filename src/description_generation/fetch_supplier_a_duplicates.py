"""Fetch duplicate records for supplier A.

Takes its input from ``supplier_e.csv``.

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

LOGGER = logging.getLogger("fetch-supplier-a-duplicates")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("supplier_e.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("supplier_e_final.csv"),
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
    cursor = mysql_conn.cursor()
    # Prepare output CSV
    output_file = args.output
    write_header = not os.path.exists(output_file)
    # Iterate through the rows in the DataFrame
    for index, row in df.iterrows():
        product_id = row["product_id"]
        property_key = row["property_key"]
        total_images = row.get(
            "total_images", 0
        )  # Use 0 or some default if column is missing

        # Prepare the SQL query
        query = """
        SELECT 
            id, 
            import_source_id,
            source_product_id,
            status
        FROM 
            fc_product 
        WHERE
           property_key = %s
           AND
           status = 'Publish'
        """

        try:
            # Execute the query
            cursor.execute(query, (property_key,))
            records = cursor.fetchall()

            LOGGER.info("Executed Query: %s", query)
            LOGGER.info("Records: %s", records)

            for record in records:
                if len(record) < 4:
                    continue  # Skip invalid records

                target_product_id = record[0]
                target_import_source_id = record[1]

                if str(product_id) == str(target_product_id):
                    continue  # Skip same product

                # Write result to output CSV
                with open(output_file, "a", encoding="utf-8", newline="") as file:
                    writer = csv.writer(file)
                    if write_header:
                        writer.writerow(
                            [
                                "source_id",
                                "source_import_source_id",
                                "target_id",
                                "target_import_source_id",
                                "total_images",
                            ]
                        )
                        write_header = False
                    writer.writerow(
                        [
                            product_id,
                            34,
                            target_product_id,
                            target_import_source_id,
                            total_images,
                        ]
                    )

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
