"""Report source coverage by chapter. A mapping does not certify a whole page."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "edition-2"


def read(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    links = read("external-links.csv")
    points = read("source-review.csv")
    print("chapter,review_points,mapped_references,chapter_references,unmapped_references")
    for number in range(1, 121):
        chapter = f"{number:03}"
        sources = {link["url"] for link in links if chapter in link["chapters"].split()}
        reviewed = [p for p in points if p["chapter"].startswith(chapter + "-")]
        mapped = {p["chapter_source"] for p in reviewed}
        if not reviewed or not mapped <= sources:
            raise ValueError(f"Check Chapter {chapter} review and citation inventory")
        print(chapter, len(reviewed), len(mapped), len(sources), len(sources - mapped), sep=",")


if __name__ == "__main__":
    main()
