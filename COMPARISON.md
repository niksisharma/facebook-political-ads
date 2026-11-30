# Pure Python vs. pandas: what the comparison showed

Dataset: `data/fb_ads_president_scored_anon.csv`, with 246,745 rows and 40 columns (Facebook ads for the 2024 presidential race, anonymised and scored by illuminating).

`pandas_stats.py` imports the functions from `pure_python_stats.py` and checks both sets of results automatically. The verification section at the end of its output prints everything referred to below.

**Tool choice:** I used pandas rather than Polars. The purpose of this exercise is to see what the *default* tool does without being asked, and for most analysts that default is pandas (`read_csv`, `describe()`, `value_counts()`). The file is 113 MB and fits in memory easily, so Polars' speed would not change any conclusion.

## 1. Do the results agree?

On everything that both approaches actually compute, yes.

| Check | Result |
|---|---|
| Row and column counts | Match (246,745 × 40) |
| Missing values per column | All 40 match. Only `ad_delivery_stop_time` (2,159), `bylines` (1,009) and `estimated_audience_size` (579) have gaps. |
| Count, mean, std, min, median and max for the 26 binary flags | All match within a relative tolerance of 1e-9 |
| The same six statistics on the midpoints of `spend`, `impressions` and `estimated_audience_size` | Match |
| `nunique` and mode frequency for the 14 text columns | 13 match. `bylines` differs: 3,786 in pure Python vs 3,790 in pandas. |

The disagreements that remain each have a clear cause:

- **Floating-point summation order.** For the `spend` midpoint, the two standard deviations are `4992.560748793635` (pure Python) and `4992.560748793633` (pandas). They differ in the 16th significant digit. My code sums values in a different order from pandas' internal routines, and floating-point addition is not associative, so the last digit can change. This is why the check uses a tolerance and not `==`.
- **Whitespace (the `bylines` difference).** My loader strips every cell, but `pd.read_csv` keeps values exactly as written. As a result, `'Red First'` and `'Red First '` count as one value in pure Python and as two in pandas. 1,902 `bylines` cells and 1,193 `page_name` cells have leading or trailing spaces. For `bylines` this produces 4 extra "unique" sponsors in pandas. For `page_name` it happens not to change the count.
- **Tie-breaking.** Every `ad_id` appears exactly once, so every value is tied for "most frequent". `describe()` reports one arbitrary hash as `top` with freq 1, while my script reports the first hash it saw and says that 246,744 other values are tied. Neither "mode" means anything here, but only one of the two outputs says so.
- **Standard deviation definition.** Both use the *sample* standard deviation (dividing by n−1). pandas does this by default (`ddof=1`). In pure Python I had to choose it explicitly. If I had divided by n, every std would have been slightly off and the comparison would have failed.

## 2. Decisions pure Python forced on me that pandas made silently

1. **What counts as missing?** I had to write my own list (`""`, `NA`, `N/A`, `null`, `None`, `nan`, …). pandas has a built-in list of about 20 such strings, including `"NA"`, `"null"` and `"None"`. If a real value were the text `"None"`, or a country code like `"NA"` for Namibia, pandas would quietly turn it into NaN. Here the two lists happen to agree, but I only know that because I wrote one of them myself.
2. **Is a column numeric if one cell isn't?** I had to choose a rule: at least 95% of values must parse as numbers, and the rest are reported as ignored. pandas has an all-or-nothing rule. A single `"abc"` turns the whole column into `object`, and its numeric statistics disappear from `describe()` without any error.
3. **What type is `{'lower_bound': '200', 'upper_bound': '299'}`?** pandas calls it `object` and stops there. I had to recognise it as a range, decide how to summarise it (I used the midpoint), and decide what to do with open-ended values like `{'lower_bound': '1000001'}`. I excluded them and reported how many there were. That last decision affects the results a lot (see section 3).
4. **Dates and lists.** pandas loads the three date columns and the two list columns as plain strings. `describe()` then reports the "most frequent date" but not the date *range*, and the most frequent *whole list* rather than how often each platform appears.
5. **Which standard deviation, and which median?** Sample or population std, and the mean of the two middle values when the count is even. pandas picks for you. I had to write both.
6. **What to do with whitespace and malformed rows.** Stripping whitespace, padding short rows and truncating long rows were explicit decisions in pure Python. pandas would have raised an error on rows with too many fields and filled short rows with NaN.

## 3. What I learned about the data that pandas alone would have hidden

- **The headline numeric summary covers the least interesting columns.** `df.describe()` shows 26 columns, and all of them are 0/1 flags. The columns that actually contain quantities (`spend`, `impressions`, `estimated_audience_size`) are stored as dict-shaped text, so they are left out of the numeric summary completely. Writing a type classifier made me look at them. Once parsed, `spend` turns out to be extremely skewed. The median midpoint is $49.50 because 55% of ads fall in the lowest range ($0–99). The mean is about $1,062 and the maximum range is $450,000–499,999.
- **40% of `estimated_audience_size` values are open-ended.** 100,146 rows have only a lower bound (`1000001`, meaning "over a million"). Any midpoint or mean on this column is therefore based only on the *smaller* audiences and underestimates the true average. `impressions` has a similar but smaller problem (2,266 rows at "1,000,000+"). pandas would let you compute a mean without warning you about this.
- **The message hashes use two different letter cases.** `illuminating_scored_message` has 37,338 unique values, but only 26,338 if case is ignored. 123,676 rows have all-uppercase hashes and 123,069 have all-lowercase ones. The same message was hashed in two different formats, so a naive "number of distinct messages" is about 42% too high. Neither tool catches this by default. I noticed it only because I was reading the top-5 output line by line and saw the same hash twice.
- **IDs and names don't match one-to-one.** There are 4,475 `page_id`s but 4,546 `page_name`s. 39 page IDs have more than one name. One of them appears under dozens of different `Instagram User NNNN` names, which is probably a side effect of the anonymisation. Anyone grouping by `page_name` would split these advertisers apart.
- **The spending is concentrated.** One page, Kamala Harris, accounts for 22.5% of all ads. The top two pages account for 32%. 99.94% of ads are in USD, but there are 17 other currencies (INR, GBP, EUR, …), so summing `spend` across all rows mixes currencies.

**Main takeaway:** pandas gave the same numbers faster, but it decided several things without saying so: what counts as missing, what counts as a number, and which columns deserve a numeric summary. Writing those rules myself showed where the data is messier than `describe()` suggests.
