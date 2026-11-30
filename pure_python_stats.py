"""
pure_python_stats.py

Descriptive statistics for a CSV file using ONLY the Python standard library
(no pandas, no numpy, no third-party packages).

Usage:
    python pure_python_stats.py [path/to/file.csv]

If no path is given, data/fb_ads_president_scored_anon.csv is used.

What it reports
---------------
Dataset level : total rows, total columns, missing values per column,
                inferred data type per column.
Numeric cols  : count, mean, min, max, sample standard deviation, median.
Other cols    : count, unique values, mode (+ frequency), top 5 values.
Extras        : date ranges for date columns, midpoint statistics for
                "{'lower_bound': .., 'upper_bound': ..}" range columns, and
                element counts for list-like columns.

Edge cases handled (instead of crashing)
----------------------------------------
* Missing file, empty file, header-only file.
* Blank or duplicate header names.
* Rows with too few fields (padded as missing) or too many (extra fields
  dropped and counted).
* Missing-value markers: empty/whitespace cells and NA, N/A, null, None, nan...
* "Numeric" columns that contain stray non-numeric strings: if >= 95% of the
  non-missing values parse as numbers the column is treated as numeric and the
  stray values are ignored (and reported); otherwise it is reported as mixed.
* Columns that are entirely empty: reported as type "empty" with no stats.
* Standard deviation with fewer than two values: reported as n/a.
"""

import ast
import csv
import datetime
import math
import os
import sys
from collections import Counter

DEFAULT_PATH = os.path.join("data", "fb_ads_president_scored_anon.csv")

# Values (compared case-insensitively, after stripping) treated as missing.
MISSING_MARKERS = {"", "na", "n/a", "nan", "null", "none", "nil", "-", "?"}

# Share of non-missing values that must parse as a type for the column to be
# assigned that type.
TYPE_THRESHOLD = 0.95

DISPLAY_WIDTH = 60  # truncate long values when printing


# --------------------------------------------------------------------------
# Loading
# --------------------------------------------------------------------------

def is_missing(value):
    """Return True if a raw cell should be treated as missing."""
    return value.strip().lower() in MISSING_MARKERS


def clean_header(raw_header):
    """Give blank columns a placeholder name and de-duplicate repeated names."""
    names = []
    seen = Counter()
    for i, name in enumerate(raw_header):
        name = name.strip() or f"column_{i + 1}"
        seen[name] += 1
        if seen[name] > 1:
            name = f"{name}_{seen[name]}"
        names.append(name)
    return names


def load_csv(path):
    """
    Stream the CSV once and collect, per column, a Counter of the non-missing
    stripped values plus a Counter of the missing markers seen.

    Storing value -> frequency instead of every value keeps memory low (most
    columns repeat values heavily) and is all we need for every statistic.
    """
    csv.field_size_limit(2 ** 31 - 1)

    info = {
        "path": path,
        "header": [],
        "header_warnings": [],
        "n_rows": 0,
        "short_rows": 0,
        "long_rows": 0,
        "values": [],     # list[Counter]: non-missing value -> frequency
        "missing": [],    # list[Counter]: missing marker -> frequency
    }

    # utf-8-sig strips a byte-order mark if present; errors="replace" means a
    # badly encoded byte becomes U+FFFD instead of crashing the whole run.
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        try:
            raw_header = next(reader)
        except StopIteration:
            return None  # completely empty file

        header = clean_header(raw_header)
        if header != [h.strip() for h in raw_header]:
            info["header_warnings"].append(
                "Some header names were blank or duplicated and were renamed.")
        n_cols = len(header)
        info["header"] = header
        values = [Counter() for _ in range(n_cols)]
        missing = [Counter() for _ in range(n_cols)]

        for row in reader:
            if not row:          # csv yields [] for completely blank lines
                continue
            info["n_rows"] += 1
            if len(row) < n_cols:
                info["short_rows"] += 1
                row = row + [""] * (n_cols - len(row))
            elif len(row) > n_cols:
                info["long_rows"] += 1
                row = row[:n_cols]

            for i, cell in enumerate(row):
                stripped = cell.strip()
                if stripped.lower() in MISSING_MARKERS:
                    missing[i][stripped if stripped else "<empty>"] += 1
                else:
                    values[i][stripped] += 1

    info["values"] = values
    info["missing"] = missing
    return info


# --------------------------------------------------------------------------
# Type inference
# --------------------------------------------------------------------------

def classify_value(s):
    """
    Decide what a single non-missing string looks like.
    Returns (kind, parsed_value) where kind is one of:
    int, float, date, range, list, string.
    """
    # Integers (also catches 0/1 flags; booleans are decided per column).
    try:
        return "int", int(s)
    except ValueError:
        pass

    # Floats - but float() happily accepts "nan" and "inf", which are not
    # real measurements, so reject non-finite values.
    try:
        x = float(s)
        if math.isfinite(x):
            return "float", x
    except ValueError:
        pass

    # ISO dates such as 2024-10-21.
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        try:
            return "date", datetime.date.fromisoformat(s)
        except ValueError:
            pass

    # Python-literal dicts / lists stored as text.
    if s[0] in "{[":
        try:
            obj = ast.literal_eval(s)
        except (ValueError, SyntaxError, MemoryError, RecursionError):
            obj = None
        if isinstance(obj, dict) and ("lower_bound" in obj or "upper_bound" in obj):
            return "range", obj
        if isinstance(obj, list):
            return "list", obj

    return "string", s


def infer_column_type(counter):
    """
    Classify every distinct value, weight by frequency, and pick a column type.

    Returns a dict with:
      type      : integer | float | boolean | date | range | list | string |
                  mixed | empty
      kinds     : Counter of kind -> number of cells
      parsed    : {raw value: (kind, parsed)} for every distinct value
      ignored   : Counter of raw values that did not fit the chosen type
    """
    parsed = {}
    kinds = Counter()
    for raw, freq in counter.items():
        kind, val = classify_value(raw)
        parsed[raw] = (kind, val)
        kinds[kind] += freq

    total = sum(kinds.values())
    result = {"kinds": kinds, "parsed": parsed, "ignored": Counter()}

    if total == 0:
        result["type"] = "empty"
        return result

    numeric_cells = kinds["int"] + kinds["float"]
    if numeric_cells / total >= TYPE_THRESHOLD:
        numeric_values = {v for k, v in parsed.values() if k in ("int", "float")}
        if numeric_values <= {0, 1}:
            result["type"] = "boolean"
        elif kinds["float"] == 0:
            result["type"] = "integer"
        else:
            result["type"] = "float"
        accepted = ("int", "float")
    else:
        top_kind, top_count = kinds.most_common(1)[0]
        if top_kind in ("date", "range", "list") and top_count / total >= TYPE_THRESHOLD:
            result["type"] = top_kind
            accepted = (top_kind,)
        elif len(kinds) > 1 and numeric_cells > 0:
            result["type"] = "mixed"
            accepted = None
        else:
            result["type"] = "string"
            accepted = None

    if accepted is not None:
        for raw, freq in counter.items():
            if parsed[raw][0] not in accepted:
                result["ignored"][raw] = freq
    return result


# --------------------------------------------------------------------------
# Statistics (computed by hand)
# --------------------------------------------------------------------------

def numeric_stats(weighted):
    """
    Compute count, mean, min, max, sample std and median from a Counter of
    number -> frequency. Never expands the counter into a full list.
    """
    n = sum(weighted.values())
    if n == 0:
        return None

    total = 0.0
    for x, w in weighted.items():
        total += x * w
    mean = total / n

    # Two-pass variance: sum of squared deviations from the mean. More
    # numerically stable than sum(x^2) - n*mean^2.
    if n >= 2:
        ss = 0.0
        for x, w in weighted.items():
            ss += w * (x - mean) ** 2
        std = math.sqrt(ss / (n - 1))   # sample standard deviation
    else:
        std = None

    # Median: walk the sorted distinct values, tracking cumulative frequency,
    # until we reach the middle position(s) (0-based).
    lo_pos, hi_pos = (n - 1) // 2, n // 2
    lo_val = hi_val = None
    cumulative = 0
    for x in sorted(weighted):
        cumulative += weighted[x]
        if lo_val is None and cumulative > lo_pos:
            lo_val = x
        if cumulative > hi_pos:
            hi_val = x
            break
    median = (lo_val + hi_val) / 2

    return {
        "count": n,
        "mean": mean,
        "min": min(weighted),
        "max": max(weighted),
        "std": std,
        "median": median,
    }


def categorical_stats(counter, top_n=5):
    """Count, unique count, mode (+ ties) and top-N values from a Counter."""
    n = sum(counter.values())
    if n == 0:
        return None
    top = counter.most_common(top_n)
    mode_value, mode_freq = top[0]
    n_tied = sum(1 for f in counter.values() if f == mode_freq)
    return {
        "count": n,
        "unique": len(counter),
        "mode": mode_value,
        "mode_freq": mode_freq,
        "mode_ties": n_tied - 1,
        "top": top,
    }


def range_details(counter, parsed):
    """Midpoint statistics for {'lower_bound': .., 'upper_bound': ..} columns."""
    midpoints = Counter()
    open_ended = Counter()  # only one bound present (or unparsable bound)
    lowers, uppers = Counter(), Counter()
    for raw, freq in counter.items():
        kind, obj = parsed[raw]
        if kind != "range":
            continue
        lo = _to_number(obj.get("lower_bound"))
        hi = _to_number(obj.get("upper_bound"))
        if lo is not None:
            lowers[lo] += freq
        if hi is not None:
            uppers[hi] += freq
        if lo is not None and hi is not None:
            midpoints[(lo + hi) / 2] += freq
        else:
            open_ended[raw] += freq
    return {
        "midpoint": numeric_stats(midpoints),
        "lower": numeric_stats(lowers),
        "upper": numeric_stats(uppers),
        "open_ended": open_ended,
    }


def _to_number(v):
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def list_details(counter, parsed):
    """Element frequencies and list-length distribution for list columns."""
    elements = Counter()
    lengths = Counter()
    for raw, freq in counter.items():
        kind, obj = parsed[raw]
        if kind != "list":
            continue
        lengths[len(obj)] += freq
        for item in obj:
            elements[str(item)] += freq
    return {"elements": elements, "lengths": lengths}


def date_details(counter, parsed):
    dates = [parsed[raw][1] for raw in counter if parsed[raw][0] == "date"]
    if not dates:
        return None
    return {"earliest": min(dates), "latest": max(dates)}


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def fmt_num(x):
    if x is None:
        return "n/a"
    if isinstance(x, int) or (isinstance(x, float) and x.is_integer() and abs(x) < 1e15):
        return f"{int(x):,}"
    return f"{x:,.4f}"


def fmt_val(v, width=DISPLAY_WIDTH):
    s = str(v).replace("\r", " ").replace("\n", " ")
    return s if len(s) <= width else s[: width - 3] + "..."


def pct(part, whole):
    return f"{100.0 * part / whole:.2f}%" if whole else "n/a"


TYPE_LABELS = {
    "integer": "integer",
    "float": "float",
    "boolean": "boolean (0/1)",
    "date": "date",
    "range": "range (dict text)",
    "list": "list (text)",
    "string": "string",
    "mixed": "mixed",
    "empty": "empty",
}

NUMERIC_TYPES = ("integer", "float", "boolean")


def print_numeric_block(stats, indent="    "):
    if stats is None:
        print(f"{indent}(no numeric values - statistics n/a)")
        return
    rows = [
        ("Count", fmt_num(stats["count"])),
        ("Mean", fmt_num(stats["mean"])),
        ("Std dev", fmt_num(stats["std"]) + ("" if stats["std"] is not None
                                             else " (needs >= 2 values)")),
        ("Min", fmt_num(stats["min"])),
        ("Median", fmt_num(stats["median"])),
        ("Max", fmt_num(stats["max"])),
    ]
    for label, value in rows:
        print(f"{indent}{label:<10}{value}")


def print_top(pairs, total, indent="    "):
    for rank, (value, freq) in enumerate(pairs, 1):
        print(f"{indent}{rank}. {fmt_val(value):<{DISPLAY_WIDTH}}  "
              f"{fmt_num(freq):>10}  ({pct(freq, total)})")


def print_categorical_block(stats, indent="    "):
    if stats is None:
        print(f"{indent}(no values)")
        return
    print(f"{indent}{'Count':<10}{fmt_num(stats['count'])}")
    print(f"{indent}{'Unique':<10}{fmt_num(stats['unique'])}")
    tie_note = (f"  [tied with {stats['mode_ties']} other value(s)]"
                if stats["mode_ties"] else "")
    print(f"{indent}{'Mode':<10}{fmt_val(stats['mode'])}  "
          f"(freq {fmt_num(stats['mode_freq'])}){tie_note}")
    print(f"{indent}Top {len(stats['top'])} values:")
    print_top(stats["top"], stats["count"], indent + "  ")


def print_report(info, columns):
    n_rows = info["n_rows"]
    header = info["header"]
    line = "=" * 100

    print(line)
    print("DATASET SUMMARY")
    print(line)
    print(f"File           : {info['path']}")
    print(f"Total rows     : {fmt_num(n_rows)}")
    print(f"Total columns  : {fmt_num(len(header))}")
    print(f"Short rows     : {fmt_num(info['short_rows'])} (missing fields padded as missing)")
    print(f"Long rows      : {fmt_num(info['long_rows'])} (extra fields dropped)")
    for w in info["header_warnings"]:
        print(f"WARNING        : {w}")
    total_missing = sum(sum(c.values()) for c in info["missing"])
    print(f"Missing cells  : {fmt_num(total_missing)} of "
          f"{fmt_num(n_rows * len(header))} ({pct(total_missing, n_rows * len(header))})")
    if n_rows == 0:
        print("NOTE           : the file has a header but no data rows.")

    # ---- overview table ----
    print()
    print(line)
    print("COLUMN OVERVIEW")
    print(line)
    name_w = max([len("Column")] + [len(h) for h in header])
    print(f"{'#':>3}  {'Column':<{name_w}}  {'Inferred type':<18}  "
          f"{'Non-null':>10}  {'Missing':>9}  {'Missing %':>9}")
    print(f"{'-' * 3}  {'-' * name_w}  {'-' * 18}  {'-' * 10}  {'-' * 9}  {'-' * 9}")
    for i, (name, col) in enumerate(zip(header, columns), 1):
        print(f"{i:>3}  {name:<{name_w}}  {TYPE_LABELS[col['type']]:<18}  "
              f"{fmt_num(col['non_null']):>10}  {fmt_num(col['n_missing']):>9}  "
              f"{pct(col['n_missing'], n_rows):>9}")

    # ---- per-column detail ----
    print()
    print(line)
    print("COLUMN DETAILS")
    print(line)
    for i, (name, col) in enumerate(zip(header, columns), 1):
        print()
        print(f"[{i}] {name}  --  {TYPE_LABELS[col['type']]}")
        print("-" * 100)
        print(f"    Missing   {fmt_num(col['n_missing'])} ({pct(col['n_missing'], n_rows)})"
              + (f"  markers: {dict(col['missing_markers'])}" if col['missing_markers'] else ""))

        ctype = col["type"]
        if ctype == "empty":
            print("    Column has no non-missing values; statistics are n/a.")
            continue

        if col["ignored"]:
            n_ign = sum(col["ignored"].values())
            examples = ", ".join(repr(fmt_val(v, 30)) for v, _ in col["ignored"].most_common(3))
            print(f"    Ignored   {fmt_num(n_ign)} value(s) that did not parse as "
                  f"{TYPE_LABELS[ctype]} (e.g. {examples})")

        if ctype in NUMERIC_TYPES:
            print_numeric_block(col["numeric"])
            if ctype == "boolean" and col["numeric"]:
                print(f"    (mean = share of 1s: {pct(col['numeric']['mean'], 1)})")
            continue

        # Non-numeric types: always show the categorical summary.
        print_categorical_block(col["categorical"])
        cat = col["categorical"]
        if ctype in ("string", "mixed") and cat and cat["count"] > 1 \
                and cat["unique"] >= 0.95 * cat["count"]:
            print("    Note: nearly every value is unique - likely an identifier.")

        if ctype == "mixed":
            breakdown = ", ".join(f"{k}: {fmt_num(v)}" for k, v in col["kinds"].most_common())
            print(f"    Value kinds: {breakdown}")

        if ctype == "date" and col["dates"]:
            print(f"    Date range: {col['dates']['earliest']} to {col['dates']['latest']}")

        if ctype == "range":
            r = col["range"]
            print("    Midpoint of (lower_bound, upper_bound):")
            print_numeric_block(r["midpoint"], "      ")
            print(f"    Lower bound min/max: {fmt_num(r['lower'] and r['lower']['min'])} / "
                  f"{fmt_num(r['lower'] and r['lower']['max'])}   "
                  f"Upper bound min/max: {fmt_num(r['upper'] and r['upper']['min'])} / "
                  f"{fmt_num(r['upper'] and r['upper']['max'])}")
            if r["open_ended"]:
                n_open = sum(r["open_ended"].values())
                ex = fmt_val(r["open_ended"].most_common(1)[0][0], 50)
                print(f"    {fmt_num(n_open)} value(s) have only one bound (open-ended) and are "
                      f"excluded from midpoint stats (e.g. {ex})")

        if ctype == "list":
            ld = col["list"]
            lengths = ", ".join(f"{k} items: {fmt_num(v)}"
                                for k, v in sorted(ld["lengths"].items())[:8])
            print(f"    List lengths: {lengths}")
            n_elem = sum(ld["elements"].values())
            print(f"    Individual elements: {fmt_num(n_elem)} total, "
                  f"{fmt_num(len(ld['elements']))} distinct. Top 5:")
            print_top(ld["elements"].most_common(5), n_elem, "      ")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def analyze(info):
    columns = []
    n_rows = info["n_rows"]
    for counter, missing in zip(info["values"], info["missing"]):
        inference = infer_column_type(counter)
        ctype = inference["type"]
        parsed = inference["parsed"]
        col = {
            "type": ctype,
            "kinds": inference["kinds"],
            "ignored": inference["ignored"],
            "non_null": sum(counter.values()),
            "n_missing": sum(missing.values()),
            "missing_markers": missing,
            "numeric": None,
            "categorical": None,
        }
        assert col["non_null"] + col["n_missing"] == n_rows

        if ctype in NUMERIC_TYPES:
            numbers = Counter()
            for raw, freq in counter.items():
                kind, val = parsed[raw]
                if kind in ("int", "float"):
                    numbers[val] += freq
            col["numeric"] = numeric_stats(numbers)
        elif ctype != "empty":
            # For date/range/list columns, values that did not parse as that
            # type are reported as "ignored" and kept out of the frequencies.
            accepted = counter - inference["ignored"]
            col["categorical"] = categorical_stats(accepted)
            if ctype == "date":
                col["dates"] = date_details(counter, parsed)
            elif ctype == "range":
                col["range"] = range_details(counter, parsed)
            elif ctype == "list":
                col["list"] = list_details(counter, parsed)
        columns.append(col)
    return columns


def main(argv):
    # Page names etc. can contain characters a Windows console code page
    # cannot encode; replace them rather than crash on print().
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    path = argv[1] if len(argv) > 1 else DEFAULT_PATH
    if not os.path.isfile(path):
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1

    try:
        info = load_csv(path)
    except csv.Error as exc:
        print(f"Error: could not parse CSV ({exc})", file=sys.stderr)
        return 1

    if info is None:
        print(f"Error: {path} is empty (no header row).", file=sys.stderr)
        return 1

    columns = analyze(info)
    print_report(info, columns)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
