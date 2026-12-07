import csv
from collections import Counter
from functools import cache
from pathlib import Path


@cache
def district_rows():
    path = Path(__file__).with_name("data") / "lgd_districts.csv"
    with path.open(encoding="utf-8", newline="") as source:
        return tuple(csv.DictReader(source))


@cache
def district_disambiguation():
    rows = district_rows()
    counts = Counter(row["name"].casefold() for row in rows)
    return {
        row["code"]: row["state"] for row in rows if counts[row["name"].casefold()] > 1
    }


def district_option_label(district):
    state = district_disambiguation().get(district.code)
    return f"{district.name} ({state})" if state else district.name
