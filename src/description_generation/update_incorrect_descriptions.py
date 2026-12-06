"""Regenerate the descriptions that a review marked as incorrect.

Calls an HTTP API. Work is spread across a pool of workers.

Configuration comes from the environment: ``NEARBY_API_URL``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests

LOGGER = logging.getLogger("update-incorrect-descriptions")


# Function to process one ID
def process_property(property_id):
    url = f"{os.environ['NEARBY_API_URL']}/generate_discription_vr/{property_id}"
    headers = {"accept": "application/json"}

    try:
        response = requests.post(url, headers=headers, data={})
        return f"ID: {property_id}, Status: {response.status_code}"
    except Exception as e:
        return f"Error for ID {property_id}: {e}"


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("fc_product_202510151838.csv"),
        help="input CSV (default: %(default)s)",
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

    # Path to your CSV file
    csv_file = args.input
    # Read CSV (assuming column name is 'id')
    df = pd.read_csv(csv_file)
    ids = df["id"].tolist()  # change column name if different
    # Use ThreadPoolExecutor for multithreading
    max_threads = 50
    results = []
    LOGGER.info("Processing %s properties using %s threads...", len(ids), max_threads)
    with ThreadPoolExecutor(max_workers=max_threads) as executor:
        futures = {executor.submit(process_property, pid): pid for pid in ids}
        for future in as_completed(futures):
            result = future.result()
            LOGGER.info(result)
            results.append(result)
    LOGGER.info("\nAll tasks completed.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
