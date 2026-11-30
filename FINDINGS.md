# A few large buyers, a late surge, and an opponent-centred conversation: Facebook ads in the 2024 presidential race

*Every figure below is reproduced by `python findings_analysis.py`. Method notes and caveats are at the end.*

## Overview

The dataset contains 246,745 Facebook and Instagram ads from Meta's Ad Library connected to the 2024 US presidential race. Each ad has been scored by the illuminating project for message type, topic and candidate mentions. Meta does not report exact spend, only a range (for example "$100–199"). Using the midpoint of each range, these ads cost about **$262 million**. The bounds put the true figure somewhere between $227M and $296M. Almost all of the activity falls in the general-election year: 91% of ads began delivery in 2024. A smaller wave of 22,040 ads in 2023 covers the early primary season.

## A market dominated by a handful of committees

On paper, 3,786 distinct funding entities appear in the data. In practice, three of them account for half of all spending: the **Harris Victory Fund ($52.9M), Harris for President ($46.6M) and the Biden Victory Fund ($34.5M)**. Together they make up 51% of estimated spend. The top ten sponsors account for 67%, and 101 sponsors are enough to reach 90%. The remaining 3,685 sponsors share what is left. The median sponsor spent about $700, and 56% of sponsors spent less than $1,000 in total. The Gini coefficient of sponsor spending is 0.97, which is close to the theoretical maximum of 1 (all money from a single sponsor). Most ads are similarly small: 55% fall in Meta's lowest range of $0–99.

Spending was also heavily one-sided. I matched the largest committees to the candidate or party they support. Democratic-aligned committees account for **$159.5M (61%)** of spend, and Republican-aligned committees for **$34.3M (13%)**, a ratio of nearly 5 to 1. The remaining 26% comes from minor candidates, issue groups, commercial pages and sponsors I could not attribute. Page by page, the gap is even starker: the Kamala Harris page alone carried $83M of ads, the Donald J. Trump page $20M.

One finding I did not expect: the Harris campaign did not only advertise as itself. Ads paid for by "Harris for President" ran on pages with names like news outlets, including **The Daily Scroll, The Voices of Today and Headlines 2024**. Together these pages carried about 12,200 ads and roughly $8M in spend. The campaign also ran a few ads on established media brands such as Glamour, Essence, BET and mitú. The paid-for-by label is the only place the true sponsor shows up. A reader of the dataset who grouped ads by page name would count these as three independent publishers.

## Timing: events matter, but the calendar matters more

Weekly spend (by the week each ad started delivering) stayed between about $1M and $3M from January to June 2024. The primaries are barely visible. Ads that started on the day of the Iowa caucuses cost about $121,000, and those that started on Super Tuesday about $221,000. The first clear spike is the **week of the June 27 Biden–Trump debate**, at $4.8M. Most of the ads starting on debate day were paid for by the Biden Victory Fund.

The real break comes on **July 21, the day Biden withdrew and endorsed Harris**. That single day saw $9.0M of new ads, $8.2M of them from the Biden Victory Fund. Of the Biden Victory Fund ads that started that day, 236 were already running on the Kamala Harris page. The two weeks around the withdrawal each passed $12M, and weekly spend never fell back to its spring level. Other events show up in smaller ways:
- The **September 10 Harris–Trump debate** was among the six largest single days ($5.2M started, $4.0M of it from the Harris Victory Fund).
- On the opening day of the Republican convention, the largest advertiser was the *Biden* Victory Fund, which looks like deliberate counter-programming.
- The July 13 assassination attempt left almost no trace: 91 ads and $24,000.

After those events, the steady approach of Election Day takes over. Spend rose week after week through October and peaked at **$32.2M in the week ending October 27**. The largest single day in the whole dataset is October 28 ($11.3M). Then the data stops abruptly: only 10 ads start on October 29, and a few dozen across the following week. This is almost certainly the date the data was collected, not a real drop in advertising. The final, and probably most expensive, week of the campaign is missing.

## Who gets mentioned: the opponent

Donald Trump is mentioned in **39% of all ads**, almost twice Kamala Harris's 22%. Joe Biden follows at 16%, JD Vance at 5% and Tim Walz at 3%. (I merged variants like "President Trump" and "Donald Trump".) Nearly 30% of ads mention no candidate at all.

The relationship between spend and mentions runs in the opposite direction from what one might expect. Democratic-aligned committees paid for **58% of the spend on ads that mention Trump**, while Republican committees paid for only 8.5%. Democratic committees mentioned the opposing ticket in 40% of their ads and their own in only 27%. Nearly a third of their ads named only the opponent. Republican committees were more balanced (22% opponent, 20% own). So being the most-mentioned candidate largely reflects how much the *other* side spent attacking you. Trump's prominence in this data was mostly paid for by his opponents. The one exception is JD Vance: more of the spend on ads that mention him came from Republican committees (44%) than from Democratic ones (39%).

The topic labels show two different campaign strategies. Weighted by spend, Democratic ads raised health care (13%) and women's issues (7.5%), topics that are essentially absent from Republican ads (0.1% each). Republican ads raised immigration (6.7% vs 0.3%). The calls to action also differ. Both sides asked for money at similar rates (about 36%), but Republican ads urged people to vote more than twice as often (31% vs 13%).

## What the data cannot tell us, and what surprised me

**Geography is missing.** Meta's Ad Library records where each ad was delivered, but this extract has no region, state or location column. Any pattern by place can only be inferred indirectly. For example, sponsors such as Cardinal & Pine (North Carolina) and The Keystone (Pennsylvania) are local-news brands in swing states. That is too little to support conclusions.

**Scam-like advertising is a real presence.** The illuminating classifier flagged 7.1% of ads (17,578, about $6.9M) as likely scams. Most come from patriotic-sounding pages unrelated to any campaign, such as "Liberty Defender Group" (2,617 ads, $1.3M), "I Love My Freedom" and "American Benefits Advancement". Many of them look like merchandise or "free benefits" offers. Among sponsors I classified as Republican, the flag applies to 2.0% of spend. Among Democratic sponsors it is 0.2%.

**Smaller data issues that affect analysis:**
- The anonymised message hashes appear in both upper and lower case. This makes the number of distinct messages look 42% higher than it is (37,338 vs 26,338).
- 39 page IDs carry more than one page name.
- 40% of audience-size estimates have no upper bound ("over 1 million").

None of these issues show up in a default `describe()`. They are described in more detail in `COMPARISON.md`.

## Method notes and caveats

- **Spend values are midpoints of Meta's ranges.** Totals are therefore estimates. Shares and comparisons are more reliable than absolute dollar amounts.
- **Only USD ads are summed** (99.94% of rows). The remaining 146 ads in 17 other currencies are excluded.
- **Each ad's spend is assigned to its delivery start date**, not spread across the days it ran. The median ad ran for 6 days, so weekly figures are shifted slightly earlier than when the money was actually spent.
- **The party mapping covers only the largest committees I could identify with confidence** (listed in `findings_analysis.py`). "Other" includes some clearly partisan groups, so both partisan totals are lower bounds.
- **Topic, attack, scam and mention labels are model outputs from illuminating**, not hand-coded judgements.
