"""Split products into those with no description and those with a bad one.

Configuration comes from the environment: ``MYSQL_HOST``,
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

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("report-missing-descriptions")

# Batch size
BATCH_SIZE = 5000


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("production_descriptions_data.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--incorrect-descriptions",
        type=Path,
        default=Path("incorrect_descriptions.csv"),
        help="output CSV: incorrect descriptions (default: %(default)s)",
    )
    parser.add_argument(
        "--null-descriptions",
        type=Path,
        default=Path("null_descriptions.csv"),
        help="output CSV: null descriptions (default: %(default)s)",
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

    # Database configuration
    db_config = {
        "host": os.environ["MYSQL_HOST"],
        "user": os.environ["MYSQL_USER"],
        "password": os.environ["MYSQL_PASSWORD"],
        "database": os.environ["MYSQL_DATABASE"],
    }
    # File paths
    input_csv = args.input
    incorrect_output_csv = args.incorrect_descriptions
    null_output_csv = args.null_descriptions
    # Create output files with headers (if not exist)
    for file_path in [incorrect_output_csv, null_output_csv]:
        if not os.path.exists(file_path):
            with open(file_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["id"])
    # Read all IDs from input CSV
    df = pd.read_csv(input_csv)
    ids = df["id"].tolist()
    total = len(ids)
    LOGGER.info("Starting check for %s IDs (batch size: %s)", total, BATCH_SIZE)
    # Connect to DB
    connection = mysql.connector.connect(**db_config)
    cursor = connection.cursor(dictionary=True)
    # Batch processing
    for start in range(0, total, BATCH_SIZE):
        end = min(start + BATCH_SIZE, total)
        batch_ids = ids[start:end]

        incorrect_ids = []
        null_ids = []

        for product_id in batch_ids:
            query = "SELECT dynamic_description FROM fc_product WHERE id = %s"
            cursor.execute(query, (product_id,))
            result = cursor.fetchone()

            if result:
                description = result["dynamic_description"]
                if not description or description.strip() == "":
                    null_ids.append(product_id)
                elif "This Condo" in description:
                    incorrect_ids.append(product_id)
            else:
                null_ids.append(product_id)

        # Save batch results immediately
        if incorrect_ids:
            with open(incorrect_output_csv, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerows([[pid] for pid in incorrect_ids])

        if null_ids:
            with open(null_output_csv, "a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerows([[pid] for pid in null_ids])

        progress = (end / total) * 100
        LOGGER.info("Processed %s/%s records (%s%)", end, total, progress)
    # Clean up
    cursor.close()
    connection.close()
    LOGGER.info("\n Processing complete!")
    LOGGER.info(" - Incorrect descriptions saved to: %s", incorrect_output_csv)
    LOGGER.info(" - Null/empty descriptions saved to: %s", null_output_csv)

    return 0


if __name__ == "__main__":
    sys.exit(main())
