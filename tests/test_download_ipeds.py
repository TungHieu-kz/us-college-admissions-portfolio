
import sys
import zipfile
import tempfile
import importlib.util

from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]

script = PROJECT_DIR / "04_Scraping" / "01_download_ipeds.py"

spec = importlib.util.spec_from_file_location(
    "download_ipeds",
    script,
)

module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def create_zip(path, filename, content):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(filename, content)


with tempfile.TemporaryDirectory() as temp:

    temp_dir = Path(temp)
    test_data_dir = temp_dir / "data"
    test_data_dir.mkdir()

    original_data_dir = module.DATA_DIR

    try:
        module.DATA_DIR = test_data_dir

        # TEST 1: Valid ZIP
        valid_zip = temp_dir / "valid.zip"

        create_zip(
            valid_zip,
            "sample.csv",
            "UNITID,INSTNM\n1001,College A\n",
        )

        module.validate_zip(valid_zip)
        module.extract_zip(valid_zip)

        extracted_file = test_data_dir / "sample.csv"

        assert extracted_file.exists()
        assert "College A" in extracted_file.read_text()

        print("VALID ZIP TEST: PASSED")

        # TEST 2: Corrupted ZIP
        corrupted_zip = temp_dir / "corrupted.zip"
        corrupted_zip.write_bytes(b"not a valid zip")

        try:
            module.validate_zip(corrupted_zip)
            raise AssertionError("Corrupted ZIP was accepted.")
        except RuntimeError:
            print("CORRUPTED ZIP TEST: PASSED")

        # TEST 3: Path traversal
        malicious_zip = temp_dir / "malicious.zip"

        create_zip(
            malicious_zip,
            "../outside.txt",
            "unsafe content",
        )

        try:
            module.validate_zip(malicious_zip)
            raise AssertionError("Unsafe ZIP path was accepted.")
        except RuntimeError:
            print("ZIP PATH TRAVERSAL TEST: PASSED")

        assert not (temp_dir / "outside.txt").exists()

        # TEST 4: Existing file collision
        collision_zip = temp_dir / "collision.zip"

        create_zip(
            collision_zip,
            "existing.csv",
            "new content",
        )

        existing_file = test_data_dir / "existing.csv"
        existing_file.write_text("old content")

        try:
            module.extract_zip(collision_zip)
            raise AssertionError("Existing file was overwritten.")
        except FileExistsError:
            pass

        assert existing_file.read_text() == "old content"

        print("EXISTING FILE PROTECTION TEST: PASSED")

    finally:
        module.DATA_DIR = original_data_dir


print("\nALL DOWNLOAD TESTS PASSED")
