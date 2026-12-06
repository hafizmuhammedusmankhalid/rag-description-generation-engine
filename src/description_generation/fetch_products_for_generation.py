"""Read the product rows the description generator needs out of MySQL.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import mysql.connector
import pandas as pd
from tqdm import tqdm

LOGGER = logging.getLogger("fetch-products-for-generation")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("Supplier_A_SUPPLIER_B_results.csv"),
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

    # --- DB connection ---
    mydb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mydb.cursor(dictionary=True)
    # --- Input / Output ---
    input_csv = (  # Input CSV (must have 'id' and 'ids' columns)
        "Supplier_A&SUPPLIER_B_ids.csv"
    )
    output_csv = args.output  # Output file
    # --- Read CSV ---
    df = pd.read_csv(input_csv)
    # Validate required columns
    if not {"id", "ids"}.issubset(df.columns):
        raise ValueError("Input CSV must contain columns: 'id' and 'ids'")
    results = []
    # --- Iterate each row and query DB ---
    for _, row in tqdm(df.iterrows(), total=len(df), desc="Fetching from DB"):
        property_id = row["id"]

        query = """
            SELECT id, description, import_source_id
            FROM fc_product
            WHERE id = %s
        """
        cursor.execute(query, (property_id,))
        result = cursor.fetchone()

        if result:
            results.append(
                {
                    "id": row["id"],
                    "ids": row["ids"],
                    "description": result["description"],
                    "import_source_id": result["import_source_id"],
                }
            )
        else:
            results.append(
                {
                    "id": row["id"],
                    "ids": row["ids"],
                    "description": None,
                    "import_source_id": None,
                }
            )
    # --- Save results ---
    output_df = pd.DataFrame(results)
    output_df.to_csv(output_csv, index=False)
    LOGGER.info("Done! Results saved to: %s", output_csv)
    # --- Close connections ---
    cursor.close()
    mydb.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
