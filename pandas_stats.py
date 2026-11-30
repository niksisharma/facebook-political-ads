"""
pandas_stats.py

The same analysis as pure_python_stats.py, done with pandas, followed by a
side-by-side check that the two approaches agree.

Usage:
    python pandas_stats.py [path/to/file.csv]

Why pandas (not Polars)?
    The point of this exercise is to compare a hand-written implementation
    with the tool most people reach for by default - DataFrame.describe(),
    value_counts(), info(). pandas is that default, its implicit behaviours
    (NA parsing, dtype inference, ddof=1 std) are the ones worth surfacing,
    and the dataset (~113 MB, ~250k rows) fits comfortably in memory, so
    Polars' speed advantage would not change anything here.

Sections:
    1. Structure: shape, dtypes, info()
    2. describe() for numeric and non-numeric columns
    3. Missing value counts and percentages
    4. Categorical columns: nunique(), value_counts()
    5. Derived views pandas does not do by default (dates, ranges, lists)
    6. Verification against pure_python_stats.py
"""

import ast
import math
import os
import sys

import pandas as pd

import pure_python_stats as pps

DEFAULT_PATH = pps.DEFAULT_PATH
LINE = "=" * 100

RANGE_COLS = ["estimated_audience_size", "impressions", "spend"]
LIST_COLS = ["publisher_platforms", "illuminating_mentions"]
DATE_COLS = ["ad_creation_time", "ad_delivery_start_time", "ad_delivery_stop_time"]


def section(title):
    print()
    print(LINE)
    print(title)
    print(LINE)


# --------------------------------------------------------------------------
# 1-4: the standard pandas workflow
# --------------------------------------------------------------------------

def show_structure(df):
    section("1. STRUCTURE")
    print(f"Shape: {df.shape[0]:,} rows x {df.shape[1]} columns")
    print("\nDtypes:")
    print(df.dtypes.to_string())
    print("\ninfo():")
    df.info(memory_usage="deep")


def show_describe(df):
    section("2a. describe() - numeric columns")
    print(df.describe().T.to_string(float_format=lambda x: f"{x:,.4f}"))

    section("2b. describe() - non-numeric columns")
    desc = df.describe(include="object").T
    # Truncate the long hash values so the table stays readable.
    desc["top"] = desc["top"].astype(str).map(lambda s: pps.fmt_val(s, 45))
    print(desc.to_string())


def show_missing(df):
    section("3. MISSING VALUES")
    missing = pd.DataFrame({
        "missing": df.isna().sum(),
        "missing_%": (df.isna().mean() * 100).round(2),
    })
    print(missing.to_string())
    print(f"\nTotal missing cells: {int(missing['missing'].sum()):,} "
          f"of {df.size:,}")


def show_categoricals(df):
    section("4. CATEGORICAL COLUMNS - nunique() and value_counts()")
    obj_cols = df.select_dtypes(include="object").columns
    print(df[obj_cols].nunique().to_frame("nunique").to_string())
    for col in obj_cols:
        print(f"\n--- {col} (top 5) ---")
        vc = df[col].value_counts().head(5)
        vc.index = [pps.fmt_val(v, 60) for v in vc.index]
        print(vc.to_string())


# --------------------------------------------------------------------------
# 5: things pandas left as plain strings
# --------------------------------------------------------------------------

def range_frame(series):
    """Split "{'lower_bound': 'a', 'upper_bound': 'b'}" into numeric columns."""
    lower = pd.to_numeric(series.str.extract(r"'lower_bound':\s*'([^']*)'")[0], errors="coerce")
    upper = pd.to_numeric(series.str.extract(r"'upper_bound':\s*'([^']*)'")[0], errors="coerce")
    return pd.DataFrame({"lower": lower, "upper": upper, "midpoint": (lower + upper) / 2})


def show_derived(df):
    section("5. DERIVED VIEWS (columns pandas loaded as plain text)")
    print("Dates (pd.to_datetime):")
    for col in DATE_COLS:
        d = pd.to_datetime(df[col], errors="coerce")
        print(f"  {col:<25} {d.min().date()} to {d.max().date()}  "
              f"(unparseable/missing: {d.isna().sum():,})")

    print("\nRanges - midpoint of (lower_bound, upper_bound); open-ended rows -> NaN:")
    rows = {}
    for col in RANGE_COLS:
        r = range_frame(df[col])
        rows[col] = r["midpoint"].describe()
        rows[col]["open_ended"] = (r["lower"].notna() & r["upper"].isna()).sum()
    print(pd.DataFrame(rows).T.to_string(float_format=lambda x: f"{x:,.4f}"))

    print("\nLists - individual element counts:")
    for col in LIST_COLS:
        elements = df[col].dropna().map(ast.literal_eval).explode().dropna()
        print(f"--- {col}: {len(elements):,} elements, {elements.nunique()} distinct ---")
        print(elements.value_counts().head(5).to_string())


# --------------------------------------------------------------------------
# 6: verification against the pure Python script
# --------------------------------------------------------------------------

def close(a, b):
    if a is None or b is None or (isinstance(b, float) and math.isnan(b)):
        return (a is None) and (b is None or (isinstance(b, float) and math.isnan(b)))
    return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


def pandas_numeric(series):
    s = series.dropna()
    return {
        "count": int(s.count()),
        "mean": float(s.mean()) if len(s) else None,
        "std": float(s.std()) if len(s) > 1 else None,   # pandas default ddof=1
        "min": float(s.min()) if len(s) else None,
        "median": float(s.median()) if len(s) else None,
        "max": float(s.max()) if len(s) else None,
    }


def compare_numeric(label, pure, pdx, report):
    keys = ["count", "mean", "std", "min", "median", "max"]
    if pure is None:
        report.append((label, "all", "no values", "", "SKIP"))
        return
    for k in keys:
        ok = close(pure[k], pdx[k])
        if not ok:
            report.append((label, k, pps.fmt_num(pure[k]), pps.fmt_num(pdx[k]), "DIFF"))
    if all(close(pure[k], pdx[k]) for k in keys):
        report.append((label, "count/mean/std/min/median/max", "", "", "MATCH"))


def verify(df, path):
    section("6. VERIFICATION AGAINST pure_python_stats.py")
    print("Running the pure Python analysis (this takes ~15-20 s)...")
    info = pps.load_csv(path)
    columns = dict(zip(info["header"], pps.analyze(info)))

    # --- dataset level ---
    print(f"\nRows    : pure={info['n_rows']:,}  pandas={len(df):,}  "
          f"{'MATCH' if info['n_rows'] == len(df) else 'DIFF'}")
    print(f"Columns : pure={len(info['header'])}  pandas={df.shape[1]}  "
          f"{'MATCH' if len(info['header']) == df.shape[1] else 'DIFF'}")

    # --- missing counts ---
    print("\nMissing values per column:")
    pd_missing = df.isna().sum()
    diffs = [(c, col["n_missing"], int(pd_missing[c]))
             for c, col in columns.items() if col["n_missing"] != pd_missing[c]]
    print("  all 40 columns MATCH" if not diffs else
          "\n".join(f"  DIFF {c}: pure={a} pandas={b}" for c, a, b in diffs))

    # --- type inference ---
    print("\nType inference (pure Python label vs pandas dtype):")
    pairs = pd.Series({c: f"{col['type']:<8} -> {df[c].dtype}" for c, col in columns.items()})
    print(pairs.value_counts().to_string())

    # --- numeric stats ---
    report = []
    for c, col in columns.items():
        if col["type"] in pps.NUMERIC_TYPES:
            compare_numeric(c, col["numeric"], pandas_numeric(df[c]), report)
        elif col["type"] == "range":
            compare_numeric(f"{c} (midpoint)", col["range"]["midpoint"],
                            pandas_numeric(range_frame(df[c])["midpoint"]), report)

    print("\nNumeric statistics (relative tolerance 1e-9):")
    n_match = sum(1 for r in report if r[4] == "MATCH")
    print(f"  {n_match} of {len({r[0] for r in report})} numeric columns match exactly on all six statistics")
    for label, stat, a, b, status in report:
        if status != "MATCH":
            print(f"  {status} {label}.{stat}: pure={a} pandas={b}")
    # Show one worked example so the agreement is visible, not just asserted.
    ex = "spend (midpoint)"
    ex_col = columns["spend"]["range"]["midpoint"]
    ex_pd = pandas_numeric(range_frame(df["spend"])["midpoint"])
    print(f"\n  Example - {ex}:")
    for k in ["count", "mean", "std", "min", "median", "max"]:
        print(f"    {k:<7} pure={ex_col[k]!r:<24} pandas={ex_pd[k]!r}")

    # --- categorical stats ---
    print("\nNon-numeric columns: nunique / mode frequency")
    print(f"  {'column':<30} {'pure uniq':>10} {'pandas uniq':>12} {'pure mode f':>12} "
          f"{'pandas mode f':>14}  status")
    for c, col in columns.items():
        cat = col.get("categorical")
        if cat is None:
            continue
        vc = df[c].value_counts()
        status = "MATCH" if (cat["unique"] == len(vc) and cat["mode_freq"] == vc.iloc[0]) else "DIFF"
        print(f"  {c:<30} {cat['unique']:>10,} {len(vc):>12,} {cat['mode_freq']:>12,} "
              f"{int(vc.iloc[0]):>14,}  {status}")

    # --- explain the known differences ---
    print("\nWhy some non-numeric counts differ:")
    for c in ["page_name", "bylines"]:
        s = df[c].dropna()
        padded = (s != s.str.strip()).sum()
        print(f"  {c}: {padded:,} values have leading/trailing whitespace. pandas keeps it, "
              f"pure Python strips it -> nunique pandas={s.nunique():,}, "
              f"after .str.strip()={s.str.strip().nunique():,}")
    h = df["illuminating_scored_message"]
    print(f"  illuminating_scored_message: nunique={h.nunique():,} but only "
          f"{h.str.lower().nunique():,} ignoring case (same hash in upper and lower case) - "
          f"neither tool catches this by default")
    print(f"  page_id nunique={df['page_id'].nunique():,} vs page_name nunique="
          f"{df['page_name'].nunique():,}: some pages appear under more than one name")


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)

    path = argv[1] if len(argv) > 1 else DEFAULT_PATH
    if not os.path.isfile(path):
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1

    df = pd.read_csv(path)   # deliberately default settings - see COMPARISON.md

    show_structure(df)
    show_describe(df)
    show_missing(df)
    show_categoricals(df)
    show_derived(df)
    verify(df, path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
