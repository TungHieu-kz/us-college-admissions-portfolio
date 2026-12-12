
import pandas as pd
from pathlib import Path
import sys

# 1. CONFIGURATION

PROJECT_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_DIR
    / "cleaned"
    / "IPEDS_Institutions_HD2025_cleaned.csv"
)

OUTPUT_DIR = PROJECT_DIR / "cleaned"
REPORT_DIR = PROJECT_DIR / "reports"

EXCEL_OUTPUT = OUTPUT_DIR / "IPEDS_HD2025_Final_Database.xlsx"

ACTIVE_CSV = OUTPUT_DIR / "IPEDS_Active_Institutions.csv"
REVIEW_CSV = OUTPUT_DIR / "IPEDS_Review_Institutions.csv"

REPORT_FILE = REPORT_DIR / "ipeds_filter_report.txt"

# 2. READ DATA

def main():

    print("=" * 60)
    print("STEP 04 - FILTER IPEDS INSTITUTIONS")
    print("=" * 60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    if not INPUT_FILE.exists():
        print("\nERROR: Input file not found:")
        print(INPUT_FILE)
        sys.exit(1)

    try:
        df = pd.read_csv(
            INPUT_FILE,
            dtype=str,
            encoding="utf-8-sig"
        )

    except Exception as error:
        print("\nERROR: Could not read input file.")
        print(error)
        sys.exit(1)

    raw_source_records = len(df)

    print("\nOriginal source records:", raw_source_records)

    # 3. CHECK REQUIRED COLUMNS

    required_columns = [
        "UNITID",
        "INSTNM",
        "CYACTIVE",
        "POSTSEC",
        "PSEFLAG",
        "PSET4FLG",
        "SECTOR",
        "ICLEVEL",
        "CONTROL"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        print("\nERROR: Missing required columns:")
        print(missing)
        sys.exit(1)

    # 4. STANDARDIZE VALUES

    for col in required_columns:
        df[col] = df[col].astype("string").str.strip()

    # Remove records without institution ID or name

    before_cleaning = len(df)

    df = df.dropna(
        subset=["UNITID", "INSTNM"]
    )

    df = df[
        (df["UNITID"] != "") &
        (df["INSTNM"] != "")
    ].copy()

    invalid_records_removed = (
        before_cleaning - len(df)
    )

    # Remove duplicate institution IDs

    before_deduplication = len(df)

    df = df.drop_duplicates(
        subset=["UNITID"],
        keep="first"
    ).copy()

    duplicate_records_removed = (
        before_deduplication - len(df)
    )

    # 5. CLASSIFY INSTITUTIONS

    active_mask = (
        df["CYACTIVE"].eq("1").fillna(False)
    )

    active_df = df[active_mask].copy()
    review_df = df[~active_mask].copy()

    active_df["Database_Status"] = "Active"

    review_df["Database_Status"] = "Review"

    review_df["Review_Reason"] = (
        review_df["CYACTIVE"]
        .map({
            "3": "Inactive institution"
        })
        .fillna(
            "Missing or unexpected CYACTIVE value"
        )
    )

    # 6. ADD CLASSIFICATION LABELS

    sector_labels = {
        "0": "Administrative Unit",
        "1": "Public, 4-year or above",
        "2": "Private nonprofit, 4-year or above",
        "3": "Public, 2-year",
        "4": "Private nonprofit, 2-year",
        "5": "Private for-profit, 4-year or above",
        "6": "Private for-profit, 2-year",
        "7": "Public, less-than-2-year",
        "8": "Private nonprofit, less-than-2-year",
        "9": "Private for-profit, less-than-2-year",
        "99": "Sector not reported"
    }

    level_labels = {
        "1": "4-year or higher",
        "2": "2-year",
        "3": "Less-than-2-year",
        "-3": "Not applicable"
    }

    control_labels = {
        "1": "Public",
        "2": "Private nonprofit",
        "3": "Private for-profit",
        "-3": "Not applicable"
    }

    for data in [active_df, review_df]:

        data["Sector_Label"] = (
            data["SECTOR"].map(sector_labels)
        )

        data["Institution_Level_Label"] = (
            data["ICLEVEL"].map(level_labels)
        )

        data["Control_Label"] = (
            data["CONTROL"].map(control_labels)
        )

    # 7. REORDER IMPORTANT COLUMNS

    priority_columns = [
        "UNITID",
        "INSTNM",
        "Database_Status",
        "Review_Reason",
        "CITY",
        "STABBR",
        "ZIP",
        "ADDR",
        "GENTELE",
        "WEBADDR",
        "ADMINURL",
        "SECTOR",
        "Sector_Label",
        "ICLEVEL",
        "Institution_Level_Label",
        "CONTROL",
        "Control_Label",
        "CYACTIVE",
        "POSTSEC",
        "PSEFLAG",
        "PSET4FLG"
    ]

    def reorder_columns(data):

        first = [
            col for col in priority_columns
            if col in data.columns
        ]

        remaining = [
            col for col in data.columns
            if col not in first
        ]

        return data[first + remaining]

    active_df = reorder_columns(active_df)
    review_df = reorder_columns(review_df)

    # 8. CREATE SUMMARY

    summary = pd.DataFrame({
        "Metric": [
            "Original source records",
            "Invalid ID or name removed",
            "Duplicate UNITID removed",
            "Remaining unique records",
            "Active institutions",
            "Review institutions",
            "Unique active UNITID",
            "Unique review UNITID"
        ],
        "Count": [
            raw_source_records,
            invalid_records_removed,
            duplicate_records_removed,
            len(df),
            len(active_df),
            len(review_df),
            active_df["UNITID"].nunique(),
            review_df["UNITID"].nunique()
        ]
    })

    sector_summary = (
        active_df["SECTOR"]
        .value_counts(dropna=False)
        .rename_axis("SECTOR")
        .reset_index(name="Institution_Count")
    )

    level_summary = (
        active_df["ICLEVEL"]
        .value_counts(dropna=False)
        .rename_axis("ICLEVEL")
        .reset_index(name="Institution_Count")
    )

    review_summary = (
        review_df["Review_Reason"]
        .value_counts(dropna=False)
        .rename_axis("Review_Reason")
        .reset_index(name="Institution_Count")
    )

    # 9. EXPORT CSV FILES

    active_df.to_csv(
        ACTIVE_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    review_df.to_csv(
        REVIEW_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    # 10. EXPORT EXCEL

    with pd.ExcelWriter(
        EXCEL_OUTPUT,
        engine="openpyxl"
    ) as writer:

        active_df.to_excel(
            writer,
            sheet_name="Active_Institutions",
            index=False
        )

        review_df.to_excel(
            writer,
            sheet_name="Review_Institutions",
            index=False
        )

        summary.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        sector_summary.to_excel(
            writer,
            sheet_name="Sector_Summary",
            index=False
        )

        level_summary.to_excel(
            writer,
            sheet_name="Level_Summary",
            index=False
        )

        review_summary.to_excel(
            writer,
            sheet_name="Review_Summary",
            index=False
        )

    # 11. GENERATE REPORT

    report = [
        "IPEDS HD2025 FILTER REPORT",
        "=" * 50,
        f"Original source records: {raw_source_records}",
        f"Invalid ID or name removed: {invalid_records_removed}",
        f"Duplicate UNITID removed: {duplicate_records_removed}",
        f"Remaining unique records: {len(df)}",
        f"Active institutions: {len(active_df)}",
        f"Review institutions: {len(review_df)}",
        "",
        "ACTIVE CYACTIVE VALUES:",
        active_df["CYACTIVE"].value_counts(dropna=False).to_string(),
        "",
        "ACTIVE PSET4FLG VALUES:",
        active_df["PSET4FLG"].value_counts(dropna=False).to_string(),
        "",
        "ACTIVE POSTSEC VALUES:",
        active_df["POSTSEC"].value_counts(dropna=False).to_string(),
        "",
        "REVIEW REASONS:",
        review_summary.to_string(index=False),
        "",
        "OUTPUT FILES:",
        EXCEL_OUTPUT.name,
        ACTIVE_CSV.name,
        REVIEW_CSV.name,
        "",
        "Note: This report does not include raw institution records."
    ]

    REPORT_FILE.write_text(
        "\n".join(report),
        encoding="utf-8"
    )

    # 12. FINISH

    print("\n" + "=" * 60)
    print("FILTERING COMPLETED!")
    print("=" * 60)

    print("Original source records:", raw_source_records)
    print("Invalid records removed:", invalid_records_removed)
    print("Duplicate records removed:", duplicate_records_removed)
    print("Remaining unique records:", len(df))
    print("Active institutions:", len(active_df))
    print("Review institutions:", len(review_df))

    print("\nExcel:", EXCEL_OUTPUT.name)
    print("Active CSV:", ACTIVE_CSV.name)
    print("Review CSV:", REVIEW_CSV.name)
    print("Report:", REPORT_FILE.name)


if __name__ == "__main__":
    main()
