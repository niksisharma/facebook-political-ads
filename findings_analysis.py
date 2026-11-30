"""
findings_analysis.py

Reproduces every number quoted in FINDINGS.md.

Usage:
    python findings_analysis.py [path/to/file.csv]

Conventions (see FINDINGS.md "Method notes"):
  * Meta reports spend only as a range ("$100-199"). Point estimates use
    the midpoint; low/high totals use the bounds.
  * Only USD ads are summed (99.94% of rows) so currencies are not mixed.
  * Text fields are whitespace-stripped (see COMPARISON.md).
  * "Side" is a hand-curated mapping of the largest sponsors (bylines) to
    Democratic- or Republican-aligned committees; everything else is
    "Other" (minor candidates, issue groups, commercial pages, unknowns).
"""

import ast
import sys

import numpy as np
import pandas as pd

import pure_python_stats as pps

DEM = {
    "HARRIS VICTORY FUND", "HARRIS FOR PRESIDENT", "BIDEN VICTORY FUND",
    "BIDEN FOR PRESIDENT", "FF PAC", "DSCC", "AB PAC",
    "Democratic Action, democraticgovernors.org, not authorized by any "
    "candidate or candidate's committee.",
    "DNC SERVICES CORP./DEM. NAT'L COMMITTEE", "MOVEON.ORG POLITICAL ACTION",
    "VOTEVETS", "WOMEN VOTE!", "SCHIFF FOR SENATE", "Vindman for Congress",
    "Forward Blue", "Working America",
}
REP = {
    "Trump National Committee JFC", "DONALD J. TRUMP FOR PRESIDENT 2024, INC.",
    "America PAC", "TRUMP 47 COMMITTEE, INC.", "REPUBLICAN NATIONAL COMMITTEE",
    "PRESERVE AMERICA PAC", "TRUMP SAVE AMERICA JOINT FUNDRAISING COMMITTEE",
    "AMERICANS FOR PROSPERITY ACTION, INC.(AFP ACTION)", "AMERICANS FOR PROSPERITY",
    "NRSC", "NRCC",
}
# Merge spelling variants of the same person in illuminating_mentions.
MENTION_ALIASES = {"President Trump": "Donald Trump", "President Biden": "Joe Biden",
                   "Robert Kennedy": "Robert F. Kennedy"}
DEM_NAMES = {"Kamala Harris", "Joe Biden", "Tim Walz"}
REP_NAMES = {"Donald Trump", "JD Vance"}

EVENTS = {
    "2024-01-15": "Iowa caucuses",
    "2024-03-05": "Super Tuesday",
    "2024-06-27": "Biden-Trump debate",
    "2024-07-13": "Trump assassination attempt",
    "2024-07-15": "RNC opens",
    "2024-07-21": "Biden withdraws, endorses Harris",
    "2024-08-19": "DNC opens",
    "2024-09-10": "Harris-Trump debate",
    "2024-10-01": "Vance-Walz debate",
}


def header(t):
    print(f"\n{'=' * 90}\n{t}\n{'=' * 90}")


def money(x):
    return f"${x / 1e6:,.1f}M" if abs(x) >= 1e6 else f"${x:,.0f}"


def load(path):
    df = pd.read_csv(path)
    for col in ["page_name", "bylines"]:
        df[col] = df[col].str.strip()
    for col in ["spend", "impressions"]:
        lo = pd.to_numeric(df[col].str.extract(r"'lower_bound':\s*'(\d+)'")[0])
        hi = pd.to_numeric(df[col].str.extract(r"'upper_bound':\s*'(\d+)'")[0])
        df[f"{col}_lo"], df[f"{col}_hi"], df[f"{col}_mid"] = lo, hi, (lo + hi) / 2
    for col in ["ad_creation_time", "ad_delivery_start_time", "ad_delivery_stop_time"]:
        df[col] = pd.to_datetime(df[col])
    mentions = df["illuminating_mentions"].map(ast.literal_eval)
    df["mentions"] = mentions.map(lambda l: sorted({MENTION_ALIASES.get(m, m) for m in l}))
    df["side"] = np.select([df.bylines.isin(DEM), df.bylines.isin(REP)], ["Dem", "Rep"], "Other")
    return df


def concentration(df, key):
    g = df.groupby(key)["spend_mid"].sum().sort_values(ascending=False)
    share = g.cumsum() / g.sum()
    x = np.sort(g.values)
    n = len(x)
    gini = (2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum())
    print(f"{key}: {n:,} distinct | top1 {share.iloc[0]:.1%} | top3 {share.iloc[2]:.1%} | "
          f"top10 {share.iloc[9]:.1%} | sponsors for 50%: {(share < .5).sum() + 1} | "
          f"for 90%: {(share < .9).sum() + 1} | Gini {gini:.3f} | "
          f"median {money(g.median())} | under $1,000: {(g < 1000).mean():.1%}")


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    pd.set_option("display.width", 200)
    path = argv[1] if len(argv) > 1 else pps.DEFAULT_PATH
    raw = load(path)
    df = raw[raw.currency == "USD"].copy()
    total = df.spend_mid.sum()

    header("SCOPE")
    print(f"Ads: {len(raw):,} ({len(df):,} USD). Spend (USD): midpoint {money(total)}, "
          f"range {money(df.spend_lo.sum())} - {money(df.spend_hi.sum())}")
    print(f"Ads in lowest spend bucket ($0-99): {(df.spend_lo == 0).mean():.1%}")

    header("1. WHO SPENT")
    by = (df.groupby("bylines").agg(ads=("ad_id", "size"), spend=("spend_mid", "sum"))
          .sort_values("spend", ascending=False))
    by["share"] = by.spend / total
    print(by.head(12).to_string(formatters={"spend": money, "share": "{:.1%}".format}))
    concentration(df, "bylines")
    concentration(df, "page_name")

    side = df.groupby("side").agg(ads=("ad_id", "size"), spend=("spend_mid", "sum"))
    side["share"] = side.spend / total
    print("\n" + side.to_string(formatters={"spend": money, "share": "{:.1%}".format}))

    hfp = df[df.bylines == "HARRIS FOR PRESIDENT"].groupby("page_name").agg(
        ads=("ad_id", "size"), spend=("spend_mid", "sum")).sort_values("spend", ascending=False)
    print("\nPages carrying HARRIS FOR PRESIDENT ads:")
    print(hfp.to_string(formatters={"spend": money}))

    header("2. WHEN")
    start = df.ad_delivery_start_time
    print("Ads by delivery-start year:", start.dt.year.value_counts().sort_index().to_dict())
    daily = df.groupby("ad_delivery_start_time").agg(ads=("ad_id", "size"), spend=("spend_mid", "sum"))
    print("\nNew ads per day around the end of the file:")
    print(daily["2024-10-25":"2024-11-05"].to_string(formatters={"spend": money}))

    weekly = (df[start >= "2024-01-01"]
              .groupby([pd.Grouper(key="ad_delivery_start_time", freq="W-SUN"), "side"])
              .spend_mid.sum().unstack(fill_value=0))
    weekly["total"] = weekly.sum(axis=1)
    print("\nSpend by week of delivery start (week ending Sunday), $M:")
    print((weekly / 1e6).round(2).to_string())

    print("\nEvent days (ads starting that day):")
    for day, label in EVENTS.items():
        d = df[start == day]
        top = d.groupby("bylines").spend_mid.sum().nlargest(1)
        who = f"{top.index[0]} {money(top.iloc[0])}" if len(top) else "-"
        print(f"  {day} {label:<34} ads {len(d):>5,}  spend {money(d.spend_mid.sum()):>8}  top: {who}")
    print("\nTop 5 single start-days by spend:")
    print(daily.spend.nlargest(5).map(money).to_string())

    header("3. WHO WAS MENTIONED")
    ex = df.explode("mentions").dropna(subset=["mentions"])
    m = ex.groupby("mentions").agg(ads=("ad_id", "size"), spend=("spend_mid", "sum"))
    m["ad_share"] = m.ads / len(df)
    m["spend_share"] = m.spend / total
    print(m.sort_values("ads", ascending=False).head(10).to_string(
        formatters={"spend": money, "ad_share": "{:.1%}".format, "spend_share": "{:.1%}".format}))
    none = df.mentions.map(len) == 0
    print(f"No candidate mentioned: {none.mean():.1%} of ads, {df[none].spend_mid.sum() / total:.1%} of spend")
    print("\nWho paid for the ads mentioning each candidate (share of spend):")
    ct = pd.crosstab(ex.mentions, ex.side, values=ex.spend_mid, aggfunc="sum", normalize="index")
    print(ct.loc[["Donald Trump", "Kamala Harris", "Joe Biden", "JD Vance", "Tim Walz"]]
          .to_string(float_format="{:.1%}".format))
    for s, own, opp in [("Dem", DEM_NAMES, REP_NAMES), ("Rep", REP_NAMES, DEM_NAMES)]:
        sub = df[df.side == s]
        has_opp = sub.mentions.map(lambda l: bool(set(l) & opp))
        has_own = sub.mentions.map(lambda l: bool(set(l) & own))
        print(f"{s}: mention opponent {has_opp.mean():.1%}, own ticket {has_own.mean():.1%}, "
              f"opponent only {(has_opp & ~has_own).mean():.1%}")

    header("4. WHAT THE ADS SAID (spend-weighted share of ads with each label)")
    cols = ["illuminating_msg_type_attack", "illuminating_cta_subtype_fundraising",
            "illuminating_cta_subtype_voting", "illuminating_topic_economy",
            "illuminating_topic_health", "illuminating_topic_womens_issue",
            "illuminating_topic_immigration", "illuminating_incivility", "illuminating_scam"]
    w = pd.DataFrame({s: {c.replace("illuminating_", ""): np.average(g[c], weights=g.spend_mid)
                          for c in cols} for s, g in df.groupby("side")})
    print(w.to_string(float_format="{:.1%}".format))

    scam = df[df.illuminating_scam == 1]
    print(f"\nScam-flagged: {len(scam):,} ads ({len(scam) / len(df):.1%}), {money(scam.spend_mid.sum())}")
    print(scam.groupby("bylines").agg(ads=("ad_id", "size"), spend=("spend_mid", "sum"))
          .sort_values("ads", ascending=False).head(6).to_string(formatters={"spend": money}))

    header("5. DATA QUIRKS")
    h = raw.illuminating_scored_message
    print(f"Scored-message hashes: {h.nunique():,} distinct as written, "
          f"{h.str.lower().nunique():,} ignoring case")
    names = raw.groupby("page_id").page_name.nunique()
    print(f"page_ids with >1 page_name: {(names > 1).sum()}")
    print(f"Open-ended estimated_audience_size: {(raw.estimated_audience_size.str.contains('upper') == False).sum():,}")
    print("Non-USD currencies:", raw.currency[raw.currency != "USD"].value_counts().to_dict())
    print("Geographic columns present:", [c for c in raw.columns
                                          if any(k in c.lower() for k in ("region", "state", "geo", "location"))])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
