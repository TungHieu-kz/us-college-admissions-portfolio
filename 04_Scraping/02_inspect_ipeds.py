
import csv
from pathlib import Path

import pandas as pd


# CONFIGURATION

PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "data"
REPORT_DIR = PROJECT_DIR / "reports"

DATASET = "HD2025"
CHUNK_SIZE = 100_000

SUPPORTED_ENCODINGS = [
    "utf-8-sig",
    "cp1252",
    "latin1"
]
REQUIRED_COLUMNS = {
    "UNITID",
    "INSTNM",
}


def find_input_file():
    """Find exactly one HD2025 CSV file."""

    if not DATA_DIR.exists():
        raise FileNotFoundError(
            f"Data directory not found: {DATA_DIR}"
        )

    csv_files = sorted(
        file
        for file in DATA_DIR.rglob("*")
        if file.is_file()
        and file.suffix.lower() == ".csv"
        and DATASET in file.name.upper()
    )

    if not csv_files:
        raise FileNotFoundError(
            "No HD2025 CSV file found in data directory."
        )

    if len(csv_files) > 1:
        candidates = "\n".join(
            f"- {file.relative_to(DATA_DIR)}"
            for file in csv_files
        )

        raise RuntimeError(
            "Multiple HD2025 CSV files found. "
            "Please select the correct input file.\n"
            f"{candidates}"
        )

    return csv_files[0]


def read_csv_header(csv_file, encoding):
    """Read and validate the original CSV header."""

    with open(
        csv_file,
        "r",
        encoding=encoding,
        newline=""
    ) as file:

        reader = csv.reader(file)
        header = next(reader, None)

    if not header:
        raise RuntimeError("CSV file is empty or has no header.")

    normalized = [
        str(column).strip().upper()
        for column in header
    ]

    if len(normalized) != len(set(normalized)):
        raise RuntimeError(
            "Duplicate column names detected in CSV header."
        )

    missing_columns = REQUIRED_COLUMNS - set(normalized)

    if missing_columns:
        raise RuntimeError(
            "Required columns missing: "
            + ", ".join(sorted(missing_columns))
        )

    return header


def inspect_csv(csv_file):
    """Inspect CSV in chunks to reduce memory usage."""

    last_encoding_error = None

    for encoding in SUPPORTED_ENCODINGS:

        try:
            columns = read_csv_header(csv_file, encoding)

            missing_counts = {
                column: 0
                for column in columns
            }

            total_rows = 0

            for chunk in pd.read_csv(
                csv_file,
                encoding=encoding,
                chunksize=CHUNK_SIZE,
                low_memory=False
            ):

                total_rows += len(chunk)

                chunk_missing = chunk.isna().sum()

                for column in columns:
                    missing_counts[column] += int(
                        chunk_missing[column]
                    )

            print(f"Encoding: {encoding}")

            return columns, total_rows, missing_counts

        except UnicodeDecodeError as error:
            last_encoding_error = error
            continue

    raise RuntimeError(
        "Could not read CSV using supported encodings."
    ) from last_encoding_error


def create_missing_report(columns, total_rows, missing_counts):
    """Create missing-value statistics."""

    records = []

    for column in columns:

        missing_count = missing_counts[column]

        missing_percent = (
            missing_count / total_rows * 100
            if total_rows > 0
            else 0
        )

        records.append({
            "Column": column,
            "Missing_Count": missing_count,
            "Missing_Percent": round(
                missing_percent,
                2
            )
        })

    return pd.DataFrame(records).sort_values(
        "Missing_Percent",
        ascending=False
    )


def main():

    print("=" * 60)
    print("IPEDS DATA INSPECTION")
    print("=" * 60)

    # STEP 1: FIND INPUT FILE

    csv_file = find_input_file()

    print("\nSelected file:", csv_file.name)

    # STEP 2: INSPECT CSV

    columns, total_rows, missing_counts = inspect_csv(
        csv_file
    )

    # STEP 3: BASIC INFORMATION

    print("\nDATA OVERVIEW")
    print("Rows:", total_rows)
    print("Columns:", len(columns))

    print("\nCOLUMN NAMES:")

    for column in columns:
        print("-", column)

    # STEP 4: MISSING DATA

    missing = create_missing_report(
        columns,
        total_rows,
        missing_counts
    )

    print("\nMISSING DATA REPORT")
    print(missing.to_string(index=False))

    # STEP 5: SAVE REPORT

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    report_path = REPORT_DIR / "ipeds_inspection.txt"

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:

        file.write("IPEDS DATA INSPECTION REPORT\n")

        file.write(f"\nFile: {csv_file.name}\n")
        file.write(f"Rows: {total_rows}\n")
        file.write(f"Columns: {len(columns)}\n")

        file.write("\nCOLUMN NAMES:\n")

        file.write(
            "\n".join(map(str, columns))
        )

        file.write("\n\nMISSING DATA:\n")

        file.write(
            missing.to_string(index=False)
        )

        file.write(
            "\n\nNote: Raw sample records are not included "
            "in this report.\n"
        )

    print("\nREPORT SAVED: reports/ipeds_inspection.txt")
    print("\nINSPECTION COMPLETED!")


if __name__ == "__main__":
    main()
