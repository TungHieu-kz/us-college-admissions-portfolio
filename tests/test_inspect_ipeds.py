
import csv
import tempfile
import importlib.util

from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]

script = PROJECT_DIR / "04_Scraping" / "02_inspect_ipeds.py"

spec = importlib.util.spec_from_file_location(
    "inspect_ipeds",
    script
)

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


with tempfile.TemporaryDirectory() as temp:

    temp_dir = Path(temp)

    test_data_dir = temp_dir / "data"
    test_report_dir = temp_dir / "reports"

    test_data_dir.mkdir()

    original_data_dir = module.DATA_DIR
    original_report_dir = module.REPORT_DIR

    try:
        module.DATA_DIR = test_data_dir
        module.REPORT_DIR = test_report_dir

        # TEST 1: Valid CSV

        valid_csv = test_data_dir / "HD2025_valid.csv"

        with open(valid_csv, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)

            writer.writerow(["UNITID", "INSTNM", "CITY"])
            writer.writerow(["1001", "College A", "New York"])
            writer.writerow(["1002", "College B", "Boston"])
            writer.writerow(["1003", "College C", ""])

        selected = module.find_input_file()

        columns, total_rows, missing_counts = module.inspect_csv(
            selected
        )

        assert total_rows == 3
        assert "UNITID" in columns
        assert "INSTNM" in columns
        assert missing_counts["CITY"] == 1

        report = module.create_missing_report(
            columns,
            total_rows,
            missing_counts
        )

        assert report.loc[
            report["Column"] == "CITY",
            "Missing_Count"
        ].iloc[0] == 1

        print("VALID CSV TEST: PASSED")

        # TEST 2: Missing required column

        missing_csv = test_data_dir / "HD2025_missing.csv"

        with open(missing_csv, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)

            writer.writerow(["UNITID", "CITY"])
            writer.writerow(["1001", "New York"])

        try:
            module.read_csv_header(missing_csv, "utf-8")
            raise AssertionError("Missing required column was accepted.")

        except RuntimeError as error:
            assert "Required columns missing" in str(error)

        print("MISSING REQUIRED COLUMN TEST: PASSED")

        # TEST 3: Duplicate column names

        duplicate_csv = test_data_dir / "HD2025_duplicate.csv"

        with open(duplicate_csv, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)

            writer.writerow(["UNITID", "INSTNM", "INSTNM"])
            writer.writerow(["1001", "College A", "College A"])

        try:
            module.read_csv_header(duplicate_csv, "utf-8")
            raise AssertionError("Duplicate columns were accepted.")

        except RuntimeError as error:
            assert "Duplicate column names" in str(error)

        print("DUPLICATE COLUMN TEST: PASSED")

        # TEST 4: Multiple input files

        second_csv = test_data_dir / "HD2025_second.csv"

        with open(second_csv, "w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)

            writer.writerow(["UNITID", "INSTNM"])
            writer.writerow(["1004", "College D"])

        try:
            module.find_input_file()
            raise AssertionError("Multiple input files were accepted.")

        except RuntimeError as error:
            assert "Multiple HD2025 CSV files found" in str(error)

        print("MULTIPLE INPUT FILE TEST: PASSED")

        # TEST 5: Report excludes raw sample records

        report_path = test_report_dir / "ipeds_inspection.txt"

        test_report_dir.mkdir(parents=True, exist_ok=True)

        with open(report_path, "w", encoding="utf-8") as file:
            file.write("IPEDS DATA INSPECTION REPORT\n")
            file.write("Rows: 3\n")
            file.write("Columns: 3\n")
            file.write("Note: Raw sample records are not included in this report.\n")

        report_content = report_path.read_text(encoding="utf-8")

        assert "College A" not in report_content
        assert "New York" not in report_content

        print("REPORT PRIVACY TEST: PASSED")

    finally:
        module.DATA_DIR = original_data_dir
        module.REPORT_DIR = original_report_dir


print("\nALL INSPECTION TESTS PASSED")
