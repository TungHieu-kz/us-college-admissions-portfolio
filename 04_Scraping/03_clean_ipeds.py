
import sys
from pathlib import Path

import pandas as pd

# 1. CONFIGURATION


PROJECT_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_DIR / "data"
OUTPUT_DIR = PROJECT_DIR / "cleaned"
REPORT_DIR = PROJECT_DIR / "reports"

INPUT_PATTERN = "HD2025*.csv"

OUTPUT_EXCEL = OUTPUT_DIR / "IPEDS_Institutions_HD2025_cleaned.xlsx"
OUTPUT_CSV = OUTPUT_DIR / "IPEDS_Institutions_HD2025_cleaned.csv"
REPORT_FILE = REPORT_DIR / "ipeds_cleaning_report.txt"

REQUIRED_COLUMNS = ["UNITID", "INSTNM"]

COLUMN_MAPPING = {
    "UNITID": "Institution_ID",
    "INSTNM": "Institution_Name",
    "IALIAS": "Institution_Alias",
    "ADDR": "Address",
    "CITY": "City_Name",
    "STABBR": "State",
    "ZIP": "ZIP_Code",
    "FIPS": "FIPS_Code",
    "OBEREG": "Region_Code",
    "GENTELE": "General_Phone",
    "WEBADDR": "Website",
    "ADMINURL": "Admissions_Website",
    "SECTOR": "Sector_Name",
    "ICLEVEL": "Institution_Level",
    "CONTROL": "Institution_Control",
    "HLOFFER": "Highest_Level_Offering",
    "DEGGRANT": "Degree_Granting",
}

MISSING_TOKENS = {
    "",
    "nan",
    "none",
    "null",
    "<na>",
    "n/a",
}

PRIORITY_COLUMNS = [
    "Institution_ID",
    "Institution_Name",
    "Institution_Alias",
    "Address",
    "City_Name",
    "State",
    "ZIP_Code",
    "General_Phone",
    "Website",
    "Admissions_Website",
    "Sector_Name",
    "Institution_Level",
    "Institution_Control",
    "Highest_Level_Offering",
    "Degree_Granting",
    "Missing_Website",
    "Missing_Address",
    "Missing_Phone",
]



# 2. INPUT VALIDATION

def find_input_file():
    candidates = sorted(DATA_DIR.rglob(INPUT_PATTERN))

    if not candidates:
        raise FileNotFoundError(
            f"No input file matching {INPUT_PATTERN} was found."
        )

    exact_matches = [
        file for file in candidates
        if file.name.upper() == "HD2025.CSV"
    ]

    if len(exact_matches) == 1:
        return exact_matches[0]

    if len(exact_matches) > 1:
        raise ValueError(
            "Multiple HD2025.csv files found. "
            "Please keep only the intended source file."
        )

    if len(candidates) == 1:
        return candidates[0]

    candidate_names = [
        str(file.relative_to(DATA_DIR))
        for file in candidates
    ]

    raise ValueError(
        "Multiple HD2025 CSV files found. "
        f"Please identify the correct input file: {candidate_names}"
    )


def read_input_file(input_file):
    encodings = ["utf-8-sig", "utf-8", "cp1252", "latin1"]

    for encoding in encodings:
        try:
            data = pd.read_csv(
                input_file,
                encoding=encoding,
                dtype={"UNITID": "string"},
                low_memory=False,
            )
            return data, encoding

        except UnicodeDecodeError:
            continue

    raise RuntimeError("Unable to decode the input CSV file.")



# 3. DATA CLEANING


def standardize_columns(df):
    df = df.copy()

    df.columns = (
        df.columns
        .astype(str)
        .str.strip()
        .str.upper()
    )

    duplicated_columns = df.columns[
        df.columns.duplicated(keep=False)
    ].tolist()

    if duplicated_columns:
        raise ValueError(
            "Duplicate column names detected after standardization: "
            f"{duplicated_columns}. "
            "Resolve them before cleaning to avoid data loss."
        )

    missing = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Required columns are missing: {missing}"
        )

    return df


def clean_text_columns(df):
    df = df.copy()

    text_columns = df.select_dtypes(
        include=["object", "string"]
    ).columns

    for col in text_columns:
        values = df[col].astype("string").str.strip()

        df[col] = values.mask(
            values.str.lower().isin(MISSING_TOKENS),
            pd.NA,
        )

    return df


def remove_invalid_records(df):
    df = df.copy()

    # Keep UNITID as a string identifier.
    df["UNITID"] = (
        df["UNITID"]
        .astype("string")
        .str.strip()
    )

    valid_id = df["UNITID"].str.fullmatch(
        r"\d+",
        na=False,
    )

    valid_name = (
        df["INSTNM"].notna()
        & df["INSTNM"].astype("string").str.strip().ne("")
    )

    valid_records = valid_id & valid_name

    invalid_id_count = int((~valid_id).sum())
    missing_name_count = int((valid_id & ~valid_name).sum())

    cleaned = df.loc[valid_records].copy()

    return cleaned, invalid_id_count, missing_name_count


def remove_duplicates(df):
    duplicate_count = int(
        df.duplicated(subset=["UNITID"], keep="first").sum()
    )

    cleaned = df.drop_duplicates(
        subset=["UNITID"],
        keep="first",
    ).copy()

    return cleaned, duplicate_count



# 4. STANDARDIZE OUTPUT COLUMNS


def create_standardized_columns(df):
    df = df.copy()

    for source_col, output_col in COLUMN_MAPPING.items():
        if source_col in df.columns:
            df[output_col] = df[source_col]

    quality_columns = {
        "Missing_Website": "Website",
        "Missing_Address": "Address",
        "Missing_Phone": "General_Phone",
    }

    for flag, source_col in quality_columns.items():
        if source_col in df.columns:
            df[flag] = df[source_col].isna()
        else:
            df[flag] = True

    existing_priority = [
        col for col in PRIORITY_COLUMNS
        if col in df.columns
    ]

    remaining_columns = [
        col for col in df.columns
        if col not in existing_priority
    ]

    return df[existing_priority + remaining_columns]


# 5. EXPORT AND REPORT

def export_results(df):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        OUTPUT_CSV,
        index=False,
        encoding="utf-8-sig",
    )

    # Excel supports at most 1,048,576 rows including the header.
    if len(df) > 1_048_575:
        raise ValueError(
            "The cleaned dataset exceeds Excel's row limit. "
            "CSV was saved, but Excel export was skipped."
        )

    df.to_excel(
        OUTPUT_EXCEL,
        index=False,
    )


def generate_report(
    input_file,
    encoding,
    original_rows,
    original_columns,
    invalid_id_count,
    missing_name_count,
    duplicate_count,
    df,
):
    missing_summary = (
        df.isna()
        .sum()
        .sort_values(ascending=False)
    )

    report = [
        "IPEDS HD2025 CLEANING REPORT",
        "=" * 55,
        f"Input file: {input_file.name}",
        f"Encoding: {encoding}",
        "",
        "PROCESSING SUMMARY",
        "-" * 55,
        f"Original rows: {original_rows}",
        f"Original columns: {original_columns}",
        f"Invalid UNITID records removed: {invalid_id_count}",
        f"Records with missing institution name removed: {missing_name_count}",
        f"Duplicate UNITID records removed: {duplicate_count}",
        f"Final rows: {len(df)}",
        f"Final columns: {len(df.columns)}",
        "",
        "MISSING VALUES BY COLUMN",
        "-" * 55,
        missing_summary.to_string(),
        "",
        "DATA QUALITY SUMMARY",
        "-" * 55,
    ]

    for flag in [
        "Missing_Website",
        "Missing_Address",
        "Missing_Phone",
    ]:
        if flag in df.columns:
            count = int(df[flag].sum())
            percentage = (
                count / len(df) * 100
                if len(df) else 0
            )
            report.append(
                f"{flag}: {count} ({percentage:.2f}%)"
            )

    report.extend([
        "",
        "OUTPUT FILES",
        "-" * 55,
        OUTPUT_EXCEL.name,
        OUTPUT_CSV.name,
    ])

    REPORT_FILE.write_text(
        "\n".join(report),
        encoding="utf-8",
    )



# 6. MAIN


def main():
    print("=" * 60)
    print("STEP 03 - CLEAN IPEDS DATA")
    print("=" * 60)

    try:
        input_file = find_input_file()

        print("Input file:", input_file.name)

        df, encoding = read_input_file(input_file)

        original_rows = len(df)
        original_columns = len(df.columns)

        print("Original rows:", original_rows)
        print("Original columns:", original_columns)
        print("Encoding:", encoding)

        df = standardize_columns(df)
        df = clean_text_columns(df)

        df, invalid_id_count, missing_name_count = (
            remove_invalid_records(df)
        )

        rows_after_validation = len(df)

        df, duplicate_count = remove_duplicates(df)

        df = create_standardized_columns(df)

        export_results(df)

        generate_report(
            input_file=input_file,
            encoding=encoding,
            original_rows=original_rows,
            original_columns=original_columns,
            invalid_id_count=invalid_id_count,
            missing_name_count=missing_name_count,
            duplicate_count=duplicate_count,
            df=df,
        )

        print("\nCLEANING COMPLETED")
        print("Rows after validation:", rows_after_validation)
        print("Invalid IDs removed:", invalid_id_count)
        print("Missing names removed:", missing_name_count)
        print("Duplicates removed:", duplicate_count)
        print("Final rows:", len(df))
        print("Final columns:", len(df.columns))
        print("Excel:", OUTPUT_EXCEL.name)
        print("CSV:", OUTPUT_CSV.name)
        print("Report:", REPORT_FILE.name)

    except Exception as error:
        print("\nPROCESS FAILED")
        print(f"{type(error).__name__}: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
