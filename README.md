# facebook-political-ads

Exploratory statistics on `data/fb_ads_president_scored_anon.csv` (246,745 Facebook ads from the 2024 US presidential race), computed two ways.

| Script | What it does |
|---|---|
| `pure_python_stats.py` | Standard library only. Infers each column's type, counts missing values and computes numeric and categorical statistics by hand. Handles messy cells, empty columns and malformed rows without crashing. |
| `pandas_stats.py` | The same analysis in pandas (`info`, `describe`, `value_counts`, `nunique`), then a check against the pure Python results. |
| `COMPARISON.md` | Where the results agree and where they don't, what pandas decides silently, and what the pure Python version showed about the data. |
| `findings_analysis.py` | The analysis behind FINDINGS.md: sponsor concentration, timing around campaign events, candidate mentions, and messaging by party. |
| `FINDINGS.md` | A written narrative of what the data shows. |

## Run

```
pip install -r requirements.txt      # pandas, for the last two scripts
python pure_python_stats.py [csv]    # defaults to data/fb_ads_president_scored_anon.csv
python pandas_stats.py [csv]
python findings_analysis.py [csv]
```
