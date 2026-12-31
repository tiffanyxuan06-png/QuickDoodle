"""Download the QuickDraw drawings we need (about 20,000 per category).

Run:  python -m data.download
Source: https://github.com/googlecreativelab/quickdraw-dataset (CC BY 4.0)
"""
from concurrent.futures import ThreadPoolExecutor

import requests

from src.config import CANDIDATES, CATEGORIES, RAW_DIR

URL = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/{}.ndjson"


def download(category):
    path = RAW_DIR / f"{category}.ndjson"
    if path.exists():
        return f"{category}: already downloaded"
    temporary = path.with_suffix(".part")
    with requests.get(URL.format(category), stream=True, timeout=60) as response:
        response.raise_for_status()
        with open(temporary, "wb") as file:
            for count, line in enumerate(response.iter_lines(chunk_size=1 << 16), start=1):
                file.write(line + b"\n")
                if count == CANDIDATES:
                    break
    temporary.replace(path)
    return f"{category}: {count:,} drawings"


if __name__ == "__main__":
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        for message in pool.map(download, CATEGORIES):
            print(message)
