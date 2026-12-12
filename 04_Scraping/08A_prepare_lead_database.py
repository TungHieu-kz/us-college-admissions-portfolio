import pandas as pd
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment

# 1. PATH

BASE_DIR = Path(__file__).resolve().parent.parent

INPUT_FILE = BASE_DIR / "cleaned" / "IPEDS_Admissions_Discovery.xlsx"

OUTPUT_DIR = BASE_DIR / "cleaned"
OUTPUT_DIR.mkdir(exist_ok=True)

OUTPUT_EXCEL = OUTPUT_DIR / "IPEDS_College_President_Lead_Database.xlsx"
OUTPUT_CSV = OUTPUT_DIR / "IPEDS_College_President_Lead_Database.csv"


# 2. READ DATA

print("COLLEGE PRESIDENT LEAD DATABASE")

print("\nReading IPEDS data...")

df = pd.read_excel(INPUT_FILE)

print("Total institutions:", len(df))


# 3. MAP IPEDS COLUMNS

def get_column(data, candidates):
    for col in candidates:
        if col in data.columns:
            return data[col]
    return pd.Series("", index=data.index)


result = pd.DataFrame()

# Basic information
result["Tên trường"] = get_column(
    df, ["INSTNM", "Institution_Name"]
)

result["website"] = get_column(
    df, ["Website_URL", "Website", "WEBADDR"]
)

result["Bang"] = get_column(
    df, ["STABBR", "State"]
)

# President information
result["Name"] = get_column(
    df, ["CHFNM"]
)

result["Job title"] = get_column(
    df, ["CHFTITLE"]
)


# 4. ADD LEADER TEMPLATE COLUMNS

extra_columns = [
    "Linkedin",
    "Connect in Linkedin",
    "Email",
    "Status",
    "Check",
    "Twitter",
    "Ngày gửi contact",
    "Nguời in-charge",
    "Thời gian check, update process mới nhất",
    "Tình trạng",
    "Ngày gửi",
    "Phản hồi",
    "CC",
    "Merge status",
    "Date send",
    "Số lượng gửi",
    "Tổng gửi"
]

for col in extra_columns:
    result[col] = ""


# Add automatic numbering
result.insert(0, "No.", range(1, len(result) + 1))


# 5. CLEAN BASIC DATA

result = result.fillna("")

# Remove spaces around text
for col in result.select_dtypes(include="object").columns:
    result[col] = result[col].astype(str).str.strip()

# Remove accidental string NaN
result = result.replace(["nan", "None"], "")


# 6. EXPORT EXCEL AND CSV

result.to_excel(OUTPUT_EXCEL, index=False)
result.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")


# 7. FORMAT EXCEL

wb = load_workbook(OUTPUT_EXCEL)
ws = wb.active

ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions

# Header formatting
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill(
        start_color="4472C4",
        end_color="4472C4",
        fill_type="solid"
    )
    cell.alignment = Alignment(
        horizontal="center",
        vertical="center",
        wrap_text=True
    )

# Adjust column widths
for column in ws.columns:
    max_length = 0
    column_letter = column[0].column_letter

    for cell in column:
        if cell.value:
            max_length = max(max_length, len(str(cell.value)))

    ws.column_dimensions[column_letter].width = min(
        max(max_length + 3, 12), 40
    )

ws.row_dimensions[1].height = 35

wb.save(OUTPUT_EXCEL)


# 8. SUMMARY

print("EXPORT COMPLETED")
print("Total institutions:", len(result))
print("Missing president name:", (result["Name"] == "").sum())
print("Missing job title:", (result["Job title"] == "").sum())
print("Missing website:", (result["website"] == "").sum())

print("\nOutput files:")
print("Excel:", OUTPUT_EXCEL)
print("CSV:", OUTPUT_CSV)

print("\nDone!")
