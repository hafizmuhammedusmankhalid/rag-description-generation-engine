"""Report how many of supplier A's products have a description.

Configuration comes from the environment: ``MYSQL_HOST``,
``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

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

LOGGER = logging.getLogger("report-supplier-a-description-stats")

# === Batch size for saving progress ===
SAVE_INTERVAL = 1000


# === Initialize containers ===
def load_existing_data(path):
    return pd.read_csv(path).to_dict(orient="records") if os.path.exists(path) else []


# === Helper function to save periodically ===
def save_progress():
    pd.DataFrame(duplicates_of_36).to_csv(files["duplicates_of_36"], index=False)
    pd.DataFrame(uniques).to_csv(files["uniques"], index=False)
    pd.DataFrame(duplicates_with_same_desc).to_csv(files["same_desc"], index=False)
    pd.DataFrame(duplicates_with_diff_desc).to_csv(files["diff_desc"], index=False)
    LOGGER.info("Progress saved to CSV files.\n")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("Supplier_A.csv"),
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

    # Declared global because the functions above read these names.
    global duplicates_of_36, duplicates_with_diff_desc
    global duplicates_with_same_desc, files, uniques

    # === MySQL connection details ===
    db_config = {
        "host": os.environ["MYSQL_HOST"],
        "user": os.environ["MYSQL_USER"],
        "password": os.environ["MYSQL_PASSWORD"],
        "database": os.environ["MYSQL_DATABASE"],
    }
    # === Path to your CSV file ===
    csv_path = args.input  # Must have 'property_key' and 'id' columns
    # === Output files ===
    files = {
        "duplicates_of_36": "duplicates_of_36.csv",
        "uniques": "uniques.csv",
        "same_desc": "duplicates_with_same_descriptions.csv",
        "diff_desc": "duplicates_with_not_same_descriptions.csv",
    }
    duplicates_of_36 = load_existing_data(files["duplicates_of_36"])
    uniques = load_existing_data(files["uniques"])
    duplicates_with_same_desc = load_existing_data(files["same_desc"])
    duplicates_with_diff_desc = load_existing_data(files["diff_desc"])
    # === Connect to MySQL ===
    connection = mysql.connector.connect(**db_config)
    cursor = connection.cursor(dictionary=True)
    # === Read CSV ===
    df = pd.read_csv(csv_path)
    required_cols = {"property_key", "id"}
    if not required_cols.issubset(df.columns):
        raise ValueError(f"CSV must contain columns: {required_cols}")
    LOGGER.info("Total properties to process: %s\n", len(df))
    # === Iterate through CSV property keys ===
    for idx, row in df.iterrows():
        property_key = row["property_key"]
        csv_id = row["id"]

        query = """
            SELECT id, description, import_source_id
            FROM fc_product 
            WHERE property_key = %s
        """
        cursor.execute(query, (property_key,))
        rows = cursor.fetchall()

        if not rows:
            continue

        ids = [r["id"] for r in rows]
        descriptions = [r["description"] for r in rows if r["description"] is not None]
        import_sources = [r["import_source_id"] for r in rows]

        # === Prepare output record ===
        record = {"csv_id": csv_id, "property_key": property_key, "ids": ids}

        # === Categorization ===
        if any(src == 36 for src in import_sources):
            duplicates_of_36.append(record)
        elif len(rows) == 1:
            uniques.append(record)
        else:
            if len(set(descriptions)) <= 1:
                duplicates_with_same_desc.append(record)
            else:
                duplicates_with_diff_desc.append(record)

        # === Save progress every 1000 rows ===
        if (idx + 1) % SAVE_INTERVAL == 0:
            save_progress()
            LOGGER.info("Processed %s/%s property_keys...", idx + 1, len(df))
    # === Final Save after loop ===
    save_progress()
    # === Cleanup ===
    cursor.close()
    connection.close()
    LOGGER.info("\nQuery execution complete. Results saved in:")
    for name, path in files.items():
        LOGGER.info(" - %s", path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
