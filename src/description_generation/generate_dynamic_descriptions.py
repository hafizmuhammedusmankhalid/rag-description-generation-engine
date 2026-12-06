"""Generate dynamic descriptions.

Takes its input from ``ids.csv``. Calls an HTTP API.

Configuration comes from the environment: ``INTERNAL_API_BASE_URL``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import requests

LOGGER = logging.getLogger("generate-dynamic-descriptions")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("ids.csv"),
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

    # Load CSV file
    df = pd.read_csv(args.input)
    # Loop through each row and hit the appropriate URL
    for _, row in df.iterrows():
        property_id = str(row["id"])
        LOGGER.info(property_id)
        url = (
            f"{os.environ['INTERNAL_API_BASE_URL']}/generate_discription/{property_id}"
        )

        response = requests.post(url)
        LOGGER.info(response)

    return 0


if __name__ == "__main__":
    sys.exit(main())
