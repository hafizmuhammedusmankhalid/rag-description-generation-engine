"""Delete processed rows.

Takes its input from ``supplier_b_modified_final.csv``. Writes its
results to ``supplier_b_modified_final_2.csv``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

LOGGER = logging.getLogger("delete-processed-rows")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("supplier_b_modified_final.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("supplier_b_modified_final_2.csv"),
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

    # Load the data
    df = pd.read_csv(args.input)
    # Find the rows matching the condition
    matches = df[(df["product_id"] == 8321155) & (df["target_product_id"] == 6793441)]
    # Check if any matches exist
    if not matches.empty:
        match_index = matches.index[0]
        # Keep only rows from that match onward (including header)
        df_filtered = df.loc[match_index:]
        # Save the filtered DataFrame to a new file (optional)
        df_filtered.to_csv(args.output, index=False)
        LOGGER.info("Filtered data saved successfully.")
    else:
        LOGGER.info("No matching rows found.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
