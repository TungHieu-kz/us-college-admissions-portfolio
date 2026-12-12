
import os
import sys
import shutil
import tempfile
import zipfile

from pathlib import Path, PurePosixPath
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

# 1. CONFIGURATION

DATASET = "HD2025"

DATA_PAGE = (
    "https://nces.ed.gov/ipeds/datacenter/"
    "DataFiles.aspx?year=-1"
)

PROJECT_DIR = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_DIR / "data"
ZIP_PATH = DATA_DIR / f"{DATASET}.zip"

CHUNK_SIZE = 1024 * 1024  # 1 MB

MAX_DOWNLOAD_SIZE = 2 * 1024 * 1024 * 1024  # 2 GB
MAX_EXTRACT_SIZE = 5 * 1024 * 1024 * 1024  # 5 GB
MAX_MEMBER_SIZE = 2 * 1024 * 1024 * 1024  # 2 GB
MAX_MEMBERS = 100_000

DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )
}


# 2. FIND DOWNLOAD LINK

def find_download_url(session):

    print("Connecting to NCES IPEDS...")

    with session.get(
        DATA_PAGE,
        timeout=(15, 60),
    ) as response:

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser",
        )

    for row in soup.find_all("tr"):

        for link in row.find_all("a", href=True):

            link_text = link.get_text(
                " ",
                strip=True,
            )

            if link_text == DATASET:

                download_url = urljoin(
                    DATA_PAGE,
                    link["href"],
                )

                parsed = urlparse(download_url)

                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.hostname
                    or parsed.username
                    or parsed.password
                ):
                    raise ValueError(
                        "Invalid download URL returned by NCES."
                    )

                print("Dataset found:", DATASET)
                print("Download URL:", download_url)

                return download_url

    raise RuntimeError(
        f"Could not find {DATASET} on NCES Data Files page."
    )

# 3. VALIDATE ZIP FILE

def validate_zip(zip_file):

    print("\nValidating ZIP archive...")

    try:

        with zipfile.ZipFile(zip_file, "r") as archive:

            members = archive.infolist()

            if not members:
                raise RuntimeError("ZIP archive is empty.")

            if len(members) > MAX_MEMBERS:
                raise RuntimeError(
                    "ZIP archive contains too many files."
                )

            total_size = 0
            seen_paths = set()

            for member in members:

                raw_name = member.filename

                # Reject unsafe path characters.
                if (
                    not raw_name
                    or "\x00" in raw_name
                    or "\\" in raw_name
                ):
                    raise RuntimeError(
                        f"Unsafe ZIP member name: {raw_name!r}"
                    )

                member_path = PurePosixPath(raw_name)

                # Reject absolute paths and parent traversal.
                if (
                    member_path.is_absolute()
                    or ".." in member_path.parts
                    or (
                        member_path.parts
                        and member_path.parts[0].endswith(":")
                    )
                ):
                    raise RuntimeError(
                        f"Unsafe ZIP path detected: {raw_name}"
                    )

                normalized_name = str(member_path)

                if normalized_name in seen_paths:
                    raise RuntimeError(
                        f"Duplicate ZIP member: {raw_name}"
                    )

                seen_paths.add(normalized_name)

                # Reject symbolic links.
                unix_mode = member.external_attr >> 16

                if (unix_mode & 0o170000) == 0o120000:
                    raise RuntimeError(
                        f"Symbolic link detected: {raw_name}"
                    )

                if member.file_size > MAX_MEMBER_SIZE:
                    raise RuntimeError(
                        f"ZIP member exceeds size limit: {raw_name}"
                    )

                total_size += member.file_size

                if total_size > MAX_EXTRACT_SIZE:
                    raise RuntimeError(
                        "ZIP archive exceeds total extraction size limit."
                    )

            bad_file = archive.testzip()

            if bad_file:
                raise RuntimeError(
                    f"Corrupted ZIP member: {bad_file}"
                )

    except zipfile.BadZipFile as error:

        raise RuntimeError(
            "Downloaded file is not a valid ZIP archive."
        ) from error

    print("ZIP integrity: OK")
    print("ZIP members:", len(members))
    print(
        "Uncompressed size:",
        round(total_size / 1024 / 1024, 2),
        "MB",
    )

    return members

# 4. DOWNLOAD ZIP SAFELY

def download_zip(session, download_url):

    print("\nStarting IPEDS download...")

    fd, temp_name = tempfile.mkstemp(
        prefix=f"{DATASET}_",
        suffix=".part",
        dir=DATA_DIR,
    )

    os.close(fd)

    temp_path = Path(temp_name)

    try:

        headers = {
            **HEADERS,
            "Referer": DATA_PAGE,
        }

        with session.get(
            download_url,
            headers=headers,
            timeout=(30, 180),
            stream=True,
        ) as response:

            response.raise_for_status()

            content_type = response.headers.get(
                "Content-Type",
                "",
            ).lower()

            content_length = response.headers.get(
                "Content-Length"
            )

            if content_length:

                try:
                    expected_size = int(content_length)
                except ValueError:
                    expected_size = None

                if (
                    expected_size is not None
                    and expected_size > MAX_DOWNLOAD_SIZE
                ):
                    raise RuntimeError(
                        "Download exceeds configured size limit."
                    )

            downloaded = 0
            first_chunk = True

            with temp_path.open("wb") as output:

                for chunk in response.iter_content(
                    chunk_size=CHUNK_SIZE
                ):

                    if not chunk:
                        continue

                    if first_chunk:

                        if not chunk.startswith(b"PK"):
                            raise RuntimeError(
                                "NCES returned a non-ZIP response. "
                                f"Content-Type: {content_type}; "
                                f"Final URL: {response.url}"
                            )

                        first_chunk = False

                    downloaded += len(chunk)

                    if downloaded > MAX_DOWNLOAD_SIZE:
                        raise RuntimeError(
                            "Download exceeds configured size limit."
                        )

                    output.write(chunk)

        if downloaded == 0:
            raise RuntimeError("Downloaded file is empty.")

        if first_chunk:
            raise RuntimeError("Downloaded file is empty.")

        # Verify ZIP before replacing existing ZIP.
        validate_zip(temp_path)

        # Atomic replacement after successful validation.
        os.replace(temp_path, ZIP_PATH)

        print("\nDOWNLOAD SUCCESS!")
        print("Saved:", ZIP_PATH.name)
        print(
            "File size:",
            round(downloaded / 1024 / 1024, 2),
            "MB",
        )

        return ZIP_PATH

    finally:

        if temp_path.exists():
            temp_path.unlink()

# 5. SAFE EXTRACTION


def extract_zip(zip_file):

    print("\nPreparing extraction...")

    staging_dir = Path(
        tempfile.mkdtemp(
            prefix=f".{DATASET}_extract_",
            dir=DATA_DIR,
        )
    )

    try:

        with zipfile.ZipFile(zip_file, "r") as archive:

            members = validate_zip(zip_file)

            # Extract to a temporary directory first.
            for member in members:

                relative_path = Path(
                    *PurePosixPath(member.filename).parts
                )

                destination = staging_dir / relative_path

                # Additional containment check.
                if (
                    destination.resolve() != staging_dir.resolve()
                    and staging_dir.resolve()
                    not in destination.resolve().parents
                ):
                    raise RuntimeError(
                        f"Extraction path escaped staging directory: "
                        f"{member.filename}"
                    )

                if member.is_dir():
                    destination.mkdir(
                        parents=True,
                        exist_ok=True,
                    )
                    continue

                destination.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                with archive.open(member, "r") as source:
                    with destination.open("xb") as output:

                        shutil.copyfileobj(
                            source,
                            output,
                            length=CHUNK_SIZE,
                        )

        # Check for existing files before moving anything.
        staged_files = [
            path for path in staging_dir.rglob("*")
            if path.is_file()
        ]

        collisions = [
            path.relative_to(staging_dir)
            for path in staged_files
            if (DATA_DIR / path.relative_to(staging_dir)).exists()
        ]

        if collisions:
            raise FileExistsError(
                "Extraction would overwrite existing files. "
                "No existing files were changed. "
                f"Conflicts: {collisions[:10]}"
            )

        # Move extracted files only after preflight succeeds.
        for source in staged_files:

            relative_path = source.relative_to(staging_dir)
            destination = DATA_DIR / relative_path

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            shutil.move(
                str(source),
                str(destination),
            )

            print("Extracted:", relative_path)

        print("\nEXTRACTION SUCCESS!")
        print("Files extracted:", len(staged_files))

    finally:

        if staging_dir.exists():
            shutil.rmtree(staging_dir)

# 6. MAIN


def main():

    print("=" * 60)
    print("IPEDS DATA DOWNLOADER")
    print("Dataset:", DATASET)
    print("=" * 60)

    try:

        with requests.Session() as session:

            session.headers.update(HEADERS)

            download_url = find_download_url(session)

            zip_file = download_zip(
                session,
                download_url,
            )

            extract_zip(zip_file)

        print("\nALL TASKS COMPLETED!")

    except Exception as error:

        print("\nPROCESS FAILED!")
        print(f"{type(error).__name__}: {error}")

        sys.exit(1)


if __name__ == "__main__":
    main()
