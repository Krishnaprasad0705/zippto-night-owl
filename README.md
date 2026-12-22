# Zippto Night Owl: do night deliveries pay?

India AI Open, Round 2, Data Analyst (Build).

- **Live dashboard:** https://zippto-night-owl-n3i6pyz8rovpgtumnbfzsf.streamlit.app/

## Findings (28 September to 22 November 2026)

- Each night order loses ₹21.52 (about ₹6.31 lakh over 8 weeks). Day orders earn ₹97.17.
- Break-even needs about 756 night orders a day, against 524 now.
- Hyderabad and Gurugram cause about 84% of the night loss.
- Free delivery raised night orders per user by 14.85%, but lowered night contribution per user from ₹40.30 to ₹27.82.
- About 32% of night customers order at night again in any given later week.

**Recommendation:** end free night delivery, then trial 2 night stores instead of 4 in Hyderabad and Gurugram for 4 weeks.

## Files

| File | What it does |
|---|---|
| `analysis.py` | Cleans the data and answers the 12 questions |
| `answers.md` | Answers, queries and sanity checks |
| `deeper.py`, `deeper.md` | Free delivery payoff, weekly trend and habit check |
| `make_dashboard_data.py` | Builds the small files the dashboard reads |
| `app.py` | Streamlit dashboard |

## How to run

Unzip the competition dataset into this folder, then:

```
pip install duckdb pandas streamlit altair
python analysis.py .
python deeper.py .
python make_dashboard_data.py .
streamlit run app.py
```

The raw dataset is not included in this repo.

## Cleaning and assumptions

- Removed 3,702 duplicate rows by `order_id`, and excluded test orders.
- Counted delivered orders only: 316,981.
- Shifted UTC timestamps by 5 hours 30 minutes to IST.
- Took each order's city from the store list, which fixes spelling variants.
- Counted refunds against the original order's date and time.
- Charged night store cost for every night-enabled store on all 56 nights.

## Use of AI

I used Claude to write the scripts, the dashboard and a draft of the report. I ran the scripts on the full dataset in Google Colab.
