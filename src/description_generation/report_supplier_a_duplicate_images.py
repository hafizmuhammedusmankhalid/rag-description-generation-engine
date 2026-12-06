"""Report supplier A's products that share the same photos.

Takes its input from ``epr.csv``.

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

LOGGER = logging.getLogger("report-supplier-a-duplicate-images")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("epr.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("supplier_a_remove_final.csv"),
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
    # Connect to the MySQL database
    mysql_conn = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mysql_conn.cursor()
    # Output CSV configuration
    output_file = args.output
    write_header = not os.path.exists(output_file)
    # Open output file once
    with open(output_file, "a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)

        if write_header:
            writer.writerow(
                [
                    "product_id",
                    "image_id",
                    "product_image",
                    "target_product_id",
                    "target_import_source_id",
                    "duplicate_image_id",
                ]
            )
            write_header = False

        # Iterate through each row in the DataFrame
        for index, row in df.iterrows():
            image_id = row["id"]
            product_id = row["product_id"]
            property_key = row["property_key"]
            product_image = row["product_image"]

            product_query = """
                SELECT id, import_source_id, source_product_id, status
                FROM fc_product 
                WHERE property_key = %s
            """

            try:
                cursor.execute(product_query, (property_key,))
                records = cursor.fetchall()

                for record in records:
                    if len(record) < 4:
                        continue

                    target_product_id, target_import_source_id, _, status = record

                    # Skip the same product
                    if str(product_id) == str(target_product_id):
                        continue

                    # Fetch duplicate image IDs for this product
                    image_query = """
                        SELECT id
                        FROM fc_rental_photos
                        WHERE product_id = %s
                        AND product_image = %s
                    """
                    cursor.execute(image_query, (target_product_id, product_image))
                    image_records = cursor.fetchall()

                    # Write one row per duplicate image
                    if image_records:
                        for img in image_records:
                            duplicate_image_id = img[0]
                            writer.writerow(
                                [
                                    product_id,
                                    image_id,
                                    product_image,
                                    target_product_id,
                                    target_import_source_id,
                                    duplicate_image_id,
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
