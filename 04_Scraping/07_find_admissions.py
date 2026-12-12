from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlparse
from collections import Counter
import re
import time
import pandas as pd
import requests
from bs4 import BeautifulSoup


# 1. CONFIGURATION

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = (
    BASE_DIR / "cleaned" / "IPEDS_Website_Check_Results.xlsx"
)

OUTPUT_DIR = BASE_DIR / "cleaned"

OUTPUT_EXCEL = OUTPUT_DIR / "IPEDS_Admissions_Discovery.xlsx"
OUTPUT_CSV = OUTPUT_DIR / "IPEDS_Admissions_Discovery.csv"

# TEST = True: test 10 institutions
# TEST = False: process all institutions
TEST_MODE = False
TEST_LIMIT = 10

MAX_WORKERS = 5                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     
TIMEOUT = 15

# Maximum HTML content to inspect per request
MAX_CONTENT_BYTES = 150_000

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; IPEDSResearchBot/1.0)"
    ),
    "Accept": "text/html,application/xhtml+xml,*/*"
}

# Common Admissions URL paths
COMMON_PATHS = [
    "/admissions",
    "/admissions/",
    "/apply",
    "/apply/",
    "/admissions-aid",
    "/admissions-aid/",
    "/undergraduate-admissions",
    "/graduate-admissions",
    "/future-students",
    "/prospective-students",
    "/admission"
]

# Keywords used to identify Admissions pages
ADMISSIONS_KEYWORDS = [
    "admission",
    "admissions",
    "apply",
    "application",
    "prospective student",
    "prospective students",
    "future student",
    "future students",
    "undergraduate admission",
    "graduate admission",
    "enrollment",
    "enrolment"
]

# Links containing these terms are less likely
# to be the main Admissions page.
EXCLUDED_KEYWORDS = [
    "financial aid",
    "scholarship",
    "tuition",
    "net price",
    "privacy policy",
    "cookie policy",
    "employment",
    "careers",
    "job application"
]

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# 2. URL UTILITIES
def normalize_url(value):

    if pd.isna(value):
        return None

    value = str(value).strip()

    if not value or value.lower() in ["nan", "none", "null"]:
        return None

    if value.startswith("//"):
        value = "https:" + value

    elif not value.startswith(("http://", "https://")):
        value = "https://" + value

    parsed = urlparse(value)

    if not parsed.netloc:
        return None

    if not parsed.hostname or "." not in parsed.hostname:
        return None

    if parsed.scheme not in ["http", "https"]:
        return None

    return value


def get_domain(url):

    if not url:
        return None

    return urlparse(url).netloc.lower().replace("www.", "")


def is_same_domain(url1, url2):

    return get_domain(url1) == get_domain(url2)


def contains_admissions_keyword(value):

    value = str(value).lower()

    if any(word in value for word in EXCLUDED_KEYWORDS):
        return False

    return any(
        word in value
        for word in ADMISSIONS_KEYWORDS
    )

# 3. FETCH AND INSPECT WEBSITE

def inspect_url(url, source, link_text=""):

    start_time = time.time()

    result = {
        "url": url,
        "source": source,
        "status": None,
        "http_status": None,
        "final_url": None,
        "response_time": None,
        "title": None,
        "content_score": 0,
        "error": None
    }

    try:

        response = requests.get(
            url,
            headers=HEADERS,
            timeout=TIMEOUT,
            allow_redirects=True,
            stream=True
        )

        result["response_time"] = round(
            time.time() - start_time, 2
        )

        result["http_status"] = response.status_code
        result["final_url"] = response.url

        status_code = response.status_code

        if status_code in [401, 403]:
            result["status"] = "Restricted"
            response.close()
            return result

        if status_code == 429:
            result["status"] = "Rate Limited"
            response.close()
            return result

        if status_code >= 500:
            result["status"] = "Server Error"
            response.close()
            return result

        if status_code >= 400:
            result["status"] = "HTTP Error"
            response.close()
            return result

        if status_code < 200:
            result["status"] = "HTTP Error"
            response.close()
            return result

        # Only inspect HTML pages.
        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if "html" not in content_type and content_type:
            result["status"] = "Accessible - Verify Content"
            response.close()
            return result

        # Read a limited amount of HTML.
        chunks = []
        total_bytes = 0

        for chunk in response.iter_content(8192):

            if not chunk:
                continue

            remaining = MAX_CONTENT_BYTES - total_bytes

            if remaining <= 0:
                break

            chunk = chunk[:remaining]

            chunks.append(chunk)
            total_bytes += len(chunk)

            if total_bytes >= MAX_CONTENT_BYTES:
                break

        response.close()

        html = b"".join(chunks)

        soup = BeautifulSoup(
            html,
            "html.parser"
        )

        title = ""

        if soup.title:
            title = soup.title.get_text(" ", strip=True)

        result["title"] = title[:300]

        page_text = soup.get_text(
            " ",
            strip=True
        ).lower()

        page_url = result["final_url"] or url

        # Calculate relevance score.
        score = 0

        if contains_admissions_keyword(page_url):
            score += 3

        if contains_admissions_keyword(title):
            score += 3

        if contains_admissions_keyword(link_text):
            score += 2

        for keyword in ADMISSIONS_KEYWORDS:

            if keyword in page_text:
                score += 1

        result["content_score"] = score

        if score >= 3:
            result["status"] = "Accessible - Likely Admissions"

        else:
            result["status"] = "Accessible - Verify Content"

        return result

    except requests.exceptions.SSLError as e:

        result["status"] = "SSL Error"
        result["error"] = str(e)[:300]

    except requests.exceptions.Timeout as e:

        result["status"] = "Timeout"
        result["error"] = str(e)[:300]

    except requests.exceptions.ConnectionError as e:

        result["status"] = "Connection Error"
        result["error"] = str(e)[:300]

    except requests.exceptions.RequestException as e:

        result["status"] = "Request Error"
        result["error"] = str(e)[:300]

    except Exception as e:

        result["status"] = "Processing Error"
        result["error"] = str(e)[:300]

    result["response_time"] = round(
        time.time() - start_time, 2
    )

    return result


# 4. DISCOVER ADMISSIONS LINKS FROM HOMEPAGE

def discover_admissions_links(homepage):

    discovered = []

    if not homepage:
        return discovered

    try:

        response = requests.get(
            homepage,
            headers=HEADERS,
            timeout=TIMEOUT,
            allow_redirects=True,
            stream=True
        )

        if response.status_code != 200:
            response.close()
            return discovered

        chunks = []
        total_bytes = 0

        for chunk in response.iter_content(8192):

            if not chunk:
                continue

            remaining = MAX_CONTENT_BYTES - total_bytes

            if remaining <= 0:
                break

            chunk = chunk[:remaining]

            chunks.append(chunk)
            total_bytes += len(chunk)

        final_homepage = response.url
        response.close()

        soup = BeautifulSoup(
            b"".join(chunks),
            "html.parser"
        )

        for link in soup.find_all("a", href=True):

            href = link.get("href", "").strip()

            text = link.get_text(" ", strip=True)

            combined = (text + " " + href).lower()

            if not contains_admissions_keyword(combined):
                continue

            full_url = urljoin(final_homepage, href)

            parsed = urlparse(full_url)

            if parsed.scheme not in ["http", "https"]:
                continue

            if not is_same_domain(full_url, final_homepage):
                continue

            discovered.append({
                "url": full_url,
                "text": text[:200]
            })

    except requests.exceptions.RequestException:
        pass

    except Exception:
        pass

    # Remove duplicate URLs
    unique = {}
    
    for item in discovered:
        unique.setdefault(item["url"], item)

    return list(unique.values())


# 5. PROCESS ONE INSTITUTION

def process_institution(row):

    result = {
    "Admissions_URL_Final": None,
    "Admissions_Discovery_Status": None,
    "Admissions_HTTP_Status": None,
    "Admissions_Final_URL": None,
    "Admissions_Source": None,
    "Admissions_Page_Title": None,
    "Admissions_Content_Score": None,
    "Admissions_Response_Time": None,
    "Admissions_Error": None,
    "Application_URL_Final": None,
    "Application_URL_Status": None
}    # Check APPLURL independently before any return

    application_url = normalize_url(
        row.get("APPLURL")
    )

    if application_url:

        app_check = inspect_url(
            application_url,
            "APPLURL"
        )

        result["Application_URL_Final"] = (
            app_check["final_url"] or application_url
        )

        result["Application_URL_Status"] = (
            app_check["status"]
        )

    else:

        result["Application_URL_Status"] = "Missing"

    homepage = normalize_url(
        row.get("Website_URL")
    )

    # A. Existing Admissions URLs

    existing_candidates = [
        ("Admissions_URL", row.get("Admissions_URL")),
        ("ADMINURL", row.get("ADMINURL"))
    ]

    seen = set()
    failed_results = []
    uncertain_results = []

    for source, value in existing_candidates:

        url = normalize_url(value)

        if not url or url in seen:
            continue

        seen.add(url)

        checked = inspect_url(url, source)

        if checked["status"] == "Accessible - Likely Admissions":

            return build_admissions_result(
                result, checked
            )

        if checked["status"] == "Accessible - Verify Content":

            uncertain_results.append(checked)

        else:

            failed_results.append(checked)

    # B. Discover links from homepage

    if homepage:

        discovered = discover_admissions_links(homepage)

        # Limit discovered links to avoid too many requests.
        for item in discovered[:10]:

            url = normalize_url(item["url"])

            if not url or url in seen:
                continue

            seen.add(url)

            checked = inspect_url(
                url,
                "Homepage Navigation",
                item["text"]
            )

            if checked["status"] == "Accessible - Likely Admissions":

                return build_admissions_result(
                    result, checked
                )

            if checked["status"] == "Accessible - Verify Content":

                uncertain_results.append(checked)

            else:

                failed_results.append(checked)
        # C. Try common Admissions paths

        for path in COMMON_PATHS:

            url = urljoin(
                homepage.rstrip("/") + "/",
                path.lstrip("/")
            )

            if url in seen:
                continue

            seen.add(url)

            checked = inspect_url(
                url,
                "Common Admissions Path"
            )

            if checked["status"] == "Accessible - Likely Admissions":

                return build_admissions_result(
                    result, checked
                )

            if checked["status"] == "Accessible - Verify Content":

                uncertain_results.append(checked)

            else:

                failed_results.append(checked)

    # D. Keep an accessible but uncertain page

    if uncertain_results:

        best = sorted(
            uncertain_results,
            key=lambda x: x["content_score"],
            reverse=True
        )[0]

        build_admissions_result(result, best)

    elif failed_results:

        # Prefer existing IPEDS URL over guessed paths.
        priority = {
            "Admissions_URL": 0,
            "ADMINURL": 1,
            "Homepage Navigation": 2,
            "Common Admissions Path": 3
        }

        best = min(
            failed_results,
            key=lambda x: priority.get(x["source"], 99)
        )

        build_admissions_result(result, best)

    else:

        result["Admissions_Discovery_Status"] = "Not Found"

       # E. Add review note when no Admissions page is found

    if result["Admissions_Discovery_Status"] in [
        "Not Found",
        "SSL Error",
        "HTTP Error",
        "Connection Error",
        "Timeout",
        "Restricted",
        "Rate Limited",
        "Server Error"
    ]:

        result["Admissions_Error"] = (
            result["Admissions_Error"]
            or "No accessible Admissions page found. "
               "Application URL checked separately."
        )

    return result
# 6. BUILD RESULT

def build_admissions_result(result, checked):

    result.update({
        "Admissions_URL_Final": checked["url"],
        "Admissions_Discovery_Status": checked["status"],
        "Admissions_HTTP_Status": checked["http_status"],
        "Admissions_Final_URL": checked["final_url"],
        "Admissions_Source": checked["source"],
        "Admissions_Page_Title": checked["title"],
        "Admissions_Content_Score": checked["content_score"],
        "Admissions_Response_Time": checked["response_time"],
        "Admissions_Error": checked["error"]
    })

    return result

# 7. MAIN PROGRAM

def main():

    print("=" * 65)
    print("IPEDS ADMISSIONS DISCOVERY")
    print("=" * 65)

    if not INPUT_FILE.exists():

        print("\nERROR: Input file not found!")
        print(INPUT_FILE)
        return

    print("\nReading Excel...")

    df = pd.read_excel(
        INPUT_FILE,
        sheet_name="All_Websites"
    )

    print(f"Total institutions: {len(df):,}")

    # Check required columns
    required_columns = [
        "Website_URL",
        "Admissions_URL",
        "ADMINURL",
        "APPLURL"
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:

        print("\nMissing columns:", missing)
        return

    # TEST MODE
    if TEST_MODE:

        df = df.head(TEST_LIMIT).copy()

        print(
            f"\nTEST MODE: Processing {len(df)} institutions"
        )

    else:

        print("\nFULL MODE: Processing all institutions")

    print(f"\nConcurrent workers: {MAX_WORKERS}")
    print(f"Timeout: {TIMEOUT} seconds")

    results = [None] * len(df)

    print("\nStarting discovery...\n")

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                process_institution,
                row
            ): index

            for index, row in df.iterrows()
        }

        completed = 0

        for future in as_completed(futures):

            index = futures[future]

            try:

                results[index] = future.result()

            except Exception as e:

                results[index] = {
                    "Admissions_URL_Final": None,
                    "Admissions_Discovery_Status": "Processing Error",
                    "Admissions_Error": str(e)[:300]
                }

            completed += 1

            if completed % 10 == 0 or completed == len(df):

                percentage = round(
                    completed / len(df) * 100, 1
                )

                print(
                    f"Progress: {completed}/{len(df)} "
                    f"({percentage}%)"
                )

    # Merge original data and discovery results

    result_df = pd.DataFrame(results)

    final_df = pd.concat(
        [
            df.reset_index(drop=True),
            result_df.reset_index(drop=True)
        ],
        axis=1
    )

    # Summary

    summary = (
        final_df["Admissions_Discovery_Status"]
        .fillna("Not Processed")
        .value_counts()
        .rename_axis("Status")
        .reset_index(name="Count")
    )

    application_summary = (
        final_df["Application_URL_Status"]
        .fillna("Missing")
        .value_counts()
        .rename_axis("Status")
        .reset_index(name="Count")
    )

    # Separate result sheets

    admissions_found = final_df[
        final_df["Admissions_Discovery_Status"]
        == "Accessible - Likely Admissions"
    ].copy()

    needs_review = final_df[
        final_df["Admissions_Discovery_Status"]
        != "Accessible - Likely Admissions"
    ].copy()

    application_portals = final_df[
        final_df["Application_URL_Final"].notna()
    ].copy()

    # Export CSV

    final_df.to_csv(
        OUTPUT_CSV,
        index=False,
        encoding="utf-8-sig"
    )

    # Export Excel

    with pd.ExcelWriter(
        OUTPUT_EXCEL,
        engine="openpyxl"
    ) as writer:

        final_df.to_excel(
            writer,
            sheet_name="All_Institutions",
            index=False
        )

        summary.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        admissions_found.to_excel(
            writer,
            sheet_name="Admissions_Found",
            index=False
        )

        needs_review.to_excel(
            writer,
            sheet_name="Needs_Review",
            index=False
        )

        application_portals.to_excel(
            writer,
            sheet_name="Application_Portals",
            index=False
        )

        application_summary.to_excel(
            writer,
            sheet_name="Application_Summary",
            index=False
        )

        # Format all sheets
        for worksheet in writer.sheets.values():

            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = (
                worksheet.dimensions
            )

    # Final report
    print("ADMISSIONS DISCOVERY COMPLETED!")

    print("\nWEBSITE CHECK SUMMARY:")

    print(summary.to_string(index=False))

    print("\nAPPLICATION URL SUMMARY:")

    print(application_summary.to_string(index=False))

    print("\nTotal processed:", len(final_df))

    print(
        "Likely Admissions pages:",
        len(admissions_found)
    )

    print(
        "Needs review:",
        len(needs_review)
    )

    print("\nOUTPUT FILES:")

    print("CSV:", OUTPUT_CSV)
    print("Excel:", OUTPUT_EXCEL)

    print("\nIMPORTANT:")
    print("Accessible - Likely Admissions is a candidate classification.")
    print("Manual content review is still recommended.")

# 8. RUN

if __name__ == "__main__":
    main()
