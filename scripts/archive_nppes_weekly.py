#!/usr/bin/env python3
"""Archive every weekly NPPES dissemination file listed on the CMS index (SHA-86).

The CMS index (https://download.cms.gov/nppes/NPI_Files.html — case-sensitive)
lists the most recent weekly files (typically 2-3 at a time, but the count is
not guaranteed). Once a weekly zip rotates off the index it is gone for good,
so each one must be archived while it is still listed.

The script downloads EVERY NPPES_Data_Dissemination_<MMDDYY>_<MMDDYY>_Weekly_V2.zip
the index lists that is not already in data/, sorted by the date in the
filename (no reliance on HTML order). Idempotent: existing files are skipped.
Exits 0 if everything listed is archived (or skipped); non-zero on failure.

Usage:
    python scripts/archive_nppes_weekly.py [--data-dir data/]
"""

import argparse
import re
import sys
from pathlib import Path

import requests

INDEX_URL = "https://download.cms.gov/nppes/NPI_Files.html"
BASE_URL = "https://download.cms.gov/nppes/"
WEEKLY_RE = re.compile(r"NPPES_Data_Dissemination_(\d{6})_(\d{6})_Weekly_V2\.zip")


def find_weekly_files(index_html: str) -> list[str]:
    """Return all distinct weekly zip filenames listed on the CMS index,
    sorted by the coverage-end date in the filename (not HTML order)."""
    seen: dict[str, str] = {}  # filename -> sort key
    for m in WEEKLY_RE.finditer(index_html):
        name = m.group(0)
        seen.setdefault(name, m.group(2) + m.group(1))
    return [name for name, _ in sorted(seen.items(), key=lambda kv: kv[1])]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Archive every weekly NPPES zip listed on the CMS index"
    )
    parser.add_argument(
        "--data-dir", default="data", help="directory to store zips (default: data/)"
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    print(f"Fetching CMS index: {INDEX_URL}")
    resp = requests.get(INDEX_URL, timeout=60)
    resp.raise_for_status()

    weeklies = find_weekly_files(resp.text)
    if not weeklies:
        print("ERROR: no weekly NPPES files found on the CMS index", file=sys.stderr)
        return 1
    print(f"Index lists {len(weeklies)} weekly file(s): {', '.join(weeklies)}")

    failed = False
    for weekly in weeklies:
        dest = data_dir / weekly
        if dest.exists():
            print(f"SKIP: {dest} already archived ({dest.stat().st_size:,} bytes)")
            continue

        url = BASE_URL + weekly
        print(f"Downloading {url} -> {dest}")
        try:
            with requests.get(url, stream=True, timeout=300) as dl:
                dl.raise_for_status()
                tmp = dest.with_suffix(".zip.part")
                with open(tmp, "wb") as fh:
                    for chunk in dl.iter_content(chunk_size=1 << 20):
                        fh.write(chunk)
                tmp.rename(dest)
        except requests.RequestException as exc:
            print(f"ERROR: failed to download {weekly}: {exc}", file=sys.stderr)
            failed = True
            continue

        print(f"ARCHIVED: {dest} ({dest.stat().st_size:,} bytes)")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
