
import pandas as pd
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import sys

# 1. CONFIGURATION

PROJECT_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_DIR
    / "cleaned"
    / "IPEDS_Active_Institutions.csv"
)

OUTPUT_DIR = PROJECT_DIR / "cleaned"
REPORT_DIR = PROJECT_DIR / "reports"

OUTPUT_CSV = OUTPUT_DIR / "IPEDS_URL_Ready.csv"
OUTPUT_EXCEL = OUTPUT_DIR / "IPEDS_URL_Ready.xlsx"
MISSING_CSV = OUTPUT_DIR / "IPEDS_Missing_Admissions_URL.csv"

REPORT_FILE = REPORT_DIR / "url_standardization_report.txt"

MISSING_VALUES = {
    "",
    "nan",
    "none",
    "null",
    "n/a",
    "na"
}


# 2. CHECK MISSING VALUES

def is_missing_value(value):

    if pd.isna(value):
        return True

    return str(value).strip().lower() in MISSING_VALUES


# 3. URL STANDARDIZATION FUNCTION

def normalize_url(value):

    if is_missing_value(value):
        return None

    value = str(value).strip()

    # Add scheme if missing

    if value.startswith("//"):
        value = "https:" + value

    elif "://" not in value:
        value = "https://" + value

    try:
        parsed = urlsplit(value)

        # Only accept HTTP and HTTPS

        scheme = parsed.scheme.lower()

        if scheme not in ["http", "https"]:
            return None

        # Reject URLs containing username or password

        if parsed.username is not None or parsed.password is not None:
            return None

        # A valid hostname is required

        hostname = parsed.hostname

        if not hostname:
            return None

        hostname = hostname.lower()

        # Reject whitespace in hostname

        if any(char.isspace() for char in hostname):
            return None

        # Validate port

        port = parsed.port

        # Preserve IPv6 bracket notation

        if ":" in hostname:
            hostname = f"[{hostname}]"

        # Preserve port if provided

        if port is not None:
            hostname = f"{hostname}:{port}"

        normalized = urlunsplit((
            scheme,
            hostname,
            parsed.path,
            parsed.query,
            parsed.fragment
        ))

        return normalized

    except (ValueError, TypeError):
        return None


# 4. EXTRACT WEBSITE DOMAIN

def extract_domain(url):

    if is_missing_value(url):
        return None

    try:
        return urlsplit(url).hostname

    except (ValueError, TypeError):
        return None


# 5. CLASSIFY ADMISSIONS URL

def admissions_status(row):

    original = row["ADMINURL"]
    normalized = row["Admissions_URL"]

    if is_missing_value(original):
        return "Missing"

    if normalized is None:
        return "Invalid"

    return "Provided"


# 6. MAIN PROCESS

def main():

    print("=" * 60)
    print("STEP 05 - STANDARDIZE INSTITUTION URLS")
    print("=" * 60)

    # CREATE OUTPUT DIRECTORIES

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # READ INPUT DATA

    if not INPUT_FILE.exists():
        print("\nERROR: Input file not found.")
        print(INPUT_FILE.name)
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

    print("\nTotal institutions:", len(df))

    # CHECK REQUIRED COLUMNS

    required_columns = [
        "UNITID",
        "INSTNM",
        "WEBADDR",
        "ADMINURL"
    ]

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        print("\nERROR: Missing required columns:")
        print(missing_columns)
        sys.exit(1)

    # 7. NORMALIZE WEBSITE URL

    df["Website_URL"] = (
        df["WEBADDR"].apply(normalize_url)
    )

    df["Website_Status"] = df["Website_URL"].apply(
        lambda value: (
            "Valid format"
            if value is not None
            else "Invalid or missing"
        )
    )

    # 8. NORMALIZE ADMISSIONS URL

    df["Admissions_URL"] = (
        df["ADMINURL"].apply(normalize_url)
    )

    df["Admissions_URL_Status"] = df.apply(
        admissions_status,
        axis=1
    )

    # 9. EXTRACT DOMAINS

    df["Website_Domain"] = (
        df["Website_URL"].apply(extract_domain)
    )

    df["Admissions_Domain"] = (
        df["Admissions_URL"].apply(extract_domain)
    )

    # 10. REORDER IMPORTANT COLUMNS

    priority_columns = [
        "UNITID",
        "INSTNM",
        "CITY",
        "STABBR",
        "WEBADDR",
        "Website_URL",
        "Website_Domain",
        "Website_Status",
        "ADMINURL",
        "Admissions_URL",
        "Admissions_Domain",
        "Admissions_URL_Status"
    ]

    first_columns = [
        col for col in priority_columns
        if col in df.columns
    ]

    remaining_columns = [
        col for col in df.columns
        if col not in first_columns
    ]

    df = df[first_columns + remaining_columns]

    # 11. CREATE MISSING ADMISSIONS LIST

    missing_admissions = df[
        df["Admissions_URL_Status"] != "Provided"
    ].copy()

    # 12. CREATE SUMMARY

    summary = pd.DataFrame({
        "Metric": [
            "Total institutions",
            "Website valid format",
            "Website invalid or missing",
            "Admissions URL provided",
            "Admissions URL missing",
            "Admissions URL invalid"
        ],

        "Count": [
            len(df),

            (
                df["Website_Status"] == "Valid format"
            ).sum(),

            (
                df["Website_Status"] != "Valid format"
            ).sum(),

            (
                df["Admissions_URL_Status"] == "Provided"
            ).sum(),

            (
                df["Admissions_URL_Status"] == "Missing"
            ).sum(),

            (
                df["Admissions_URL_Status"] == "Invalid"
            ).sum()
        ]
    })

    # 13. EXPORT CSV FILES

    df.to_csv(
        OUTPUT_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    missing_admissions.to_csv(
        MISSING_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    # 14. EXPORT EXCEL

    with pd.ExcelWriter(
        OUTPUT_EXCEL,
        engine="openpyxl"
    ) as writer:

        df.to_excel(
            writer,
            sheet_name="All_Institutions",
            index=False
        )

        missing_admissions.to_excel(
            writer,
            sheet_name="Missing_Admissions_URL",
            index=False
        )

        summary.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

    # 15. GENERATE REPORT

    report = [
        "IPEDS URL STANDARDIZATION REPORT",
        "=" * 50,

        f"Total institutions: {len(df)}",

        f"Website valid format: "
        f"{(df['Website_Status'] == 'Valid format').sum()}",

        f"Website invalid or missing: "
        f"{(df['Website_Status'] != 'Valid format').sum()}",

        f"Admissions URL provided: "
        f"{(df['Admissions_URL_Status'] == 'Provided').sum()}",

        f"Admissions URL missing: "
        f"{(df['Admissions_URL_Status'] == 'Missing').sum()}",

        f"Admissions URL invalid: "
        f"{(df['Admissions_URL_Status'] == 'Invalid').sum()}",

        "",
        "OUTPUT FILES:",

        OUTPUT_CSV.name,
        OUTPUT_EXCEL.name,
        MISSING_CSV.name,

        "",
        "Note: URL validation checks format only.",
        "Website accessibility is checked in the next pipeline step."
    ]

    REPORT_FILE.write_text(
        "\n".join(report),
        encoding="utf-8"
    )

    # 16. FINISH

    print("\n" + "=" * 60)
    print("URL STANDARDIZATION COMPLETED!")
    print("=" * 60)

    print(summary.to_string(index=False))

    print("\nExcel:", OUTPUT_EXCEL.name)
    print("CSV:", OUTPUT_CSV.name)
    print("Missing Admissions:", MISSING_CSV.name)
    print("Report:", REPORT_FILE.name)


if __name__ == "__main__":
    main()
