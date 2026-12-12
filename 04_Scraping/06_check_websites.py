
import pandas as pd
import requests
import time

from pathlib import Path
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor, as_completed


# 1. CONFIGURATION

PROJECT_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = PROJECT_DIR / "cleaned" / "IPEDS_URL_Ready.csv"
OUTPUT_DIR = PROJECT_DIR / "cleaned"

OUTPUT_CSV = OUTPUT_DIR / "IPEDS_Website_Check_Results.csv"
OUTPUT_EXCEL = OUTPUT_DIR / "IPEDS_Website_Check_Results.xlsx"

MAX_WORKERS = 5

CONNECT_TIMEOUT = 5
READ_TIMEOUT = 15

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IPEDSResearchBot/1.0)"
}


# 2. VALIDATE URL

def is_valid_http_url(url):

    if pd.isna(url):
        return False

    url = str(url).strip()

    if not url:
        return False

    try:
        parsed = urlsplit(url)

        if parsed.scheme.lower() not in ["http", "https"]:
            return False

        if not parsed.hostname:
            return False

        if parsed.username is not None or parsed.password is not None:
            return False

        # Validate port if provided
        _ = parsed.port

        return True

    except (ValueError, TypeError):
        return False


# 3. CHECK ONE WEBSITE

def check_website(row):

    url = row.get("Website_URL")

    result = {
        "Website_HTTP_Status": None,
        "Website_Check_Status": None,
        "Website_Final_URL": None,
        "Website_Response_Time": None,
        "Website_Error": None
    }

    if pd.isna(url) or not str(url).strip():
        result["Website_Check_Status"] = "Missing URL"
        return result

    url = str(url).strip()

    if not is_valid_http_url(url):
        result["Website_Check_Status"] = "Invalid URL"
        result["Website_Error"] = "Invalid HTTP/HTTPS URL"
        return result

    start_time = time.perf_counter()

    try:

        # Use context manager to close response automatically

        with requests.get(
            url,
            headers=HEADERS,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            allow_redirects=True,
            stream=True
        ) as response:

            elapsed = round(
                time.perf_counter() - start_time,
                2
            )

            status_code = response.status_code

            result["Website_HTTP_Status"] = status_code
            result["Website_Final_URL"] = response.url
            result["Website_Response_Time"] = elapsed

            # Classify HTTP response

            if status_code == 429:
                result["Website_Check_Status"] = "Rate Limited"

            elif status_code in [401, 403]:
                result["Website_Check_Status"] = "Restricted"

            elif 200 <= status_code < 400:
                result["Website_Check_Status"] = "Accessible"

            elif status_code >= 500:
                result["Website_Check_Status"] = "Server Error"

            else:
                result["Website_Check_Status"] = "HTTP Error"

    except requests.exceptions.Timeout:
        result["Website_Check_Status"] = "Timeout"
        result["Website_Error"] = "Request timed out"

    except requests.exceptions.SSLError:
        result["Website_Check_Status"] = "SSL Error"
        result["Website_Error"] = "SSL certificate or connection error"

    except requests.exceptions.ConnectionError:
        result["Website_Check_Status"] = "Connection Error"
        result["Website_Error"] = "Connection could not be established"

    except requests.exceptions.RequestException as error:
        result["Website_Check_Status"] = "Request Error"
        result["Website_Error"] = str(error)[:300]

    except Exception as error:
        result["Website_Check_Status"] = "Unknown Error"
        result["Website_Error"] = str(error)[:300]

    return result


# 4. MAIN PROCESS

def main():

    print("=" * 60)
    print("STEP 06 - CHECK INSTITUTION WEBSITES")
    print("=" * 60)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # READ INPUT

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE.name}"
        )

    df = pd.read_csv(
        INPUT_FILE,
        dtype=str,
        encoding="utf-8-sig"
    )

    if "Website_URL" not in df.columns:
        raise ValueError(
            "Website_URL column not found."
        )

    total_websites = len(df)

    print("\nTotal websites:", total_websites)
    print("Concurrent workers:", MAX_WORKERS)
    print("Connect timeout:", CONNECT_TIMEOUT, "seconds")
    print("Read timeout:", READ_TIMEOUT, "seconds")

    if total_websites == 0:
        print("\nNo records to check.")
        return

    # 5. CHECK WEBSITES

    results = [None] * total_websites

    completed = 0

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(check_website, row): index
            for index, row in df.iterrows()
        }

        for future in as_completed(futures):

            index = futures[future]

            try:
                results[index] = future.result()

            except Exception as error:

                results[index] = {
                    "Website_HTTP_Status": None,
                    "Website_Check_Status": "Unknown Error",
                    "Website_Final_URL": None,
                    "Website_Response_Time": None,
                    "Website_Error": str(error)[:300]
                }

            completed += 1

            if (
                completed % 100 == 0
                or completed == total_websites
            ):

                progress = (
                    completed / total_websites * 100
                )

                print(
                    f"Progress: {completed}/{total_websites} "
                    f"({progress:.1f}%)"
                )

    # 6. MERGE RESULTS

    results_df = pd.DataFrame(results)

    final_df = pd.concat(
        [
            df.reset_index(drop=True),
            results_df.reset_index(drop=True)
        ],
        axis=1
    )

    # 7. CREATE SUMMARY

    summary = (
        final_df["Website_Check_Status"]
        .value_counts(dropna=False)
        .rename_axis("Status")
        .reset_index(name="Count")
    )

    print("\nWEBSITE CHECK SUMMARY")
    print(summary.to_string(index=False))

    # 8. EXPORT CSV

    final_df.to_csv(
        OUTPUT_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    # 9. EXPORT EXCEL

    accessible = final_df[
        final_df["Website_Check_Status"] == "Accessible"
    ]

    issues = final_df[
        final_df["Website_Check_Status"] != "Accessible"
    ]

    with pd.ExcelWriter(
        OUTPUT_EXCEL,
        engine="openpyxl"
    ) as writer:

        final_df.to_excel(
            writer,
            sheet_name="All_Websites",
            index=False
        )

        summary.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        accessible.to_excel(
            writer,
            sheet_name="Accessible",
            index=False
        )

        issues.to_excel(
            writer,
            sheet_name="Needs_Review",
            index=False
        )

    # 10. FINISH

    print("\n" + "=" * 60)
    print("WEBSITE CHECK COMPLETED!")
    print("=" * 60)

    print("Total websites:", len(final_df))
    print("Accessible:", len(accessible))
    print("Needs review:", len(issues))

    print("\nCSV:", OUTPUT_CSV.name)
    print("Excel:", OUTPUT_EXCEL.name)


if __name__ == "__main__":
    main()
