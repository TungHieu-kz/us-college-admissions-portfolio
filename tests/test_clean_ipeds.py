import sys
from pathlib import Path

import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR / "04_Scraping"))

import importlib.util

script = PROJECT_DIR / "04_Scraping" / "03_clean_ipeds.py"

spec = importlib.util.spec_from_file_location("clean_ipeds", script)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

# Synthetic test data only
df = pd.DataFrame({
    "UNITID": ["1001", "1002", "1002", "", "ABC", "1003"],
    "CYACTIVE": ["1", "1", "1", "1", "1", "1"],
    "POSTSEC": ["1", "1", "1", "1", "1", "1"],
    "PSEFLAG": ["1", "1", "1", "1", "1", "1"],
    "PSET4FLG": ["1", "1", "1", "1", "1", "1"],
    "SECTOR": ["1", "2", "2", "1", "1", "1"],
    "ICLEVEL": ["1", "2", "2", "1", "1", "1"],
    "CONTROL": ["1", "2", "2", "1", "1", "1"],
    "INSTNM": [
        "College A",
        "College B",
        "College B Duplicate",
        "College Missing ID",
        "College Invalid ID",
        "   "
    ],
    "WEBADDR": [
        "https://college-a.edu",
        None,
        "https://duplicate.edu",
        "https://missing-id.edu",
        "https://invalid.edu",
        "https://blank-name.edu"
    ],
    "ADDR": [
        "Address A",
        None,
        "Address B",
        "Address C",
        "Address D",
        "Address E"
    ],
    "GENTELE": [
        "1111111111",
        None,
        "2222222222",
        "3333333333",
        "4444444444",
        "5555555555"
    ]
})

df = module.standardize_columns(df)
df = module.clean_text_columns(df)

cleaned, invalid_ids, missing_names = module.remove_invalid_records(df)
cleaned, duplicates = module.remove_duplicates(cleaned)
cleaned = module.create_standardized_columns(cleaned)
required_for_step_04 = [
    "UNITID",
    "INSTNM",
    "CYACTIVE",
    "POSTSEC",
    "PSEFLAG",
    "PSET4FLG",
    "SECTOR",
    "ICLEVEL",
    "CONTROL",
]

missing_columns = [
    col for col in required_for_step_04
    if col not in cleaned.columns
]

assert not missing_columns, (
    f"Columns required by Step 04 are missing: {missing_columns}"
)

print("STEP 04 COMPATIBILITY: PASSED")

assert invalid_ids == 2, f"Expected 2 invalid IDs, got {invalid_ids}"
assert missing_names == 1, f"Expected 1 missing name, got {missing_names}"
assert duplicates == 1, f"Expected 1 duplicate, got {duplicates}"

assert len(cleaned) == 2, f"Expected 2 final rows, got {len(cleaned)}"
assert cleaned["Institution_ID"].tolist() == ["1001", "1002"]

assert cleaned["Missing_Website"].tolist() == [False, True]
assert cleaned["Missing_Address"].tolist() == [False, True]
assert cleaned["Missing_Phone"].tolist() == [False, True]

print("ALL TESTS PASSED")
print("Invalid IDs removed:", invalid_ids)
print("Missing names removed:", missing_names)
print("Duplicate IDs removed:", duplicates)
print("Final rows:", len(cleaned))
print(cleaned[[
    "Institution_ID",
    "Institution_Name",
    "Missing_Website",
    "Missing_Address",
    "Missing_Phone"
]].to_string(index=False))
# TEST 1: Duplicate column names
duplicate_df = pd.DataFrame(
    [["1001", "College A", "College A Duplicate"]],
    columns=["UNITID", "INSTNM", "INSTNM"]
)

try:
    module.standardize_columns(duplicate_df)
    raise AssertionError("Duplicate columns were not detected.")
except ValueError as error:
    assert "Duplicate column names detected" in str(error)

print("DUPLICATE COLUMN TEST: PASSED")


# TEST 2: Missing input file
original_data_dir = module.DATA_DIR

try:
    module.DATA_DIR = PROJECT_DIR / "tests" / "empty_data"
    module.DATA_DIR.mkdir(parents=True, exist_ok=True)

    try:
        module.find_input_file()
        raise AssertionError("Missing input file was not detected.")
    except FileNotFoundError:
        print("MISSING INPUT FILE TEST: PASSED")

finally:
    module.DATA_DIR = original_data_dir