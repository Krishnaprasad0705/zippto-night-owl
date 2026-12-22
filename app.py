import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st

LAUNCH = dt.date(2026, 9, 28)
STORE_NIGHT_COST = 2300
STORES_NOW = 4  # night-enabled stores per city

st.set_page_config(page_title="Zippto Night Owl", layout="wide")


@st.cache_data
def load():
    d = pd.read_csv("dashboard_data.csv", parse_dates=["date"])
    d["date"] = d["date"].dt.date
    return d, pd.read_csv("dashboard_users.csv")


data, users = load()
cities = sorted(data.city.unique())

st.title("Zippto Night Owl: do nights pay?")

with st.sidebar:
    st.header("Filters")
    picked = st.multiselect("City", cities, default=cities)
    first, last = data.date.min(), data.date.max()
    dates = st.date_input("Order dates (IST)", (max(LAUNCH, first), last), min_value=first, max_value=last)
    group = st.selectbox("Experiment group", ["All", "free_delivery", "control"])

if not picked or len(dates) != 2:
    st.info("Pick at least one city and both a start and an end date.")
    st.stop()

start, end = dates
f = data[data.city.isin(picked) & data.date.between(start, end)]
if group != "All":
    f = f[f.experiment_group == group]
if f.empty:
    st.info("No orders match these filters.")
    st.stop()

# Store cost is charged for every night since launch, including nights with no orders.
nights = max((end - max(start, LAUNCH)).days + 1, 0)
store_cost = nights * len(picked) * STORES_NOW * STORE_NIGHT_COST
include_store = group == "All"  # store cost cannot be split between experiment groups

if not include_store:
    st.warning("A single experiment group is selected, so night contribution is shown before store cost.")

for period in ["night", "day"]:
    p = f[f.period == period]
    st.subheader("Night (00:00 to 04:00)" if period == "night" else "Day")
    if p.empty:
        st.write("No orders.")
        continue
    orders, gmv = p.orders.sum(), p.gmv.sum()
    contrib = p.contrib_before_store.sum()
    if period == "night" and include_store:
        contrib -= store_cost
    k = st.columns(6)
    k[0].metric("Orders", f"{orders:,.0f}")
    k[1].metric("Net GMV", f"₹{(gmv - p.refunded.sum()) / 1e5:,.1f} L")
    k[2].metric("Avg order value", f"₹{gmv / orders:,.2f}")
    k[3].metric("On time", f"{100 * p.on_time.sum() / p.timed_orders.sum():.2f}%")
    k[4].metric("Refund rate", f"{100 * p.refunded.sum() / gmv:.2f}%")
    k[5].metric("Contribution / order", f"₹{contrib / orders:,.2f}")

night = f[(f.period == "night") & (f.date >= LAUNCH)]
if night.empty:
    st.stop()

st.header("Night profit and loss by city")
by_city = night.groupby("city")[["orders", "contrib_before_store"]].sum().reset_index()
by_city["store_cost"] = nights * STORES_NOW * STORE_NIGHT_COST if include_store else 0
by_city["per_order"] = (by_city.contrib_before_store - by_city.store_cost) / by_city.orders
st.altair_chart(
    alt.Chart(by_city).mark_bar().encode(
        x=alt.X("per_order:Q", title="Contribution per night order (₹)"),
        y=alt.Y("city:N", sort="x", title=None),
        tooltip=["city", "orders", alt.Tooltip("per_order:Q", format=".2f")],
    ),
    width="stretch",
)

st.header("Is night demand growing?")
w = night.copy()
w["week"] = [d - dt.timedelta(days=d.weekday()) for d in w.date]
weekly = w.groupby("week")[["orders", "contrib_before_store"]].sum()
weekly["days"] = [sum(start <= wk + dt.timedelta(i) <= end and wk + dt.timedelta(i) >= LAUNCH for i in range(7))
                  for wk in weekly.index]
weekly["Night orders per day"] = weekly.orders / weekly.days
if include_store:
    margin = night.contrib_before_store.sum() / night.orders.sum()
    if margin > 0:
        weekly["Break-even"] = len(picked) * STORES_NOW * STORE_NIGHT_COST / margin
st.line_chart(weekly[[c for c in ["Night orders per day", "Break-even"] if c in weekly]])

st.header("Free delivery experiment (per assigned user, since launch)")
st.caption("Uses the city and date filters. Contribution is before night store cost.")
e = data[data.city.isin(picked) & data.date.between(max(start, LAUNCH), end)]
n_users = users[users.city.isin(picked)].groupby("experiment_group").users.sum()
rows = []
for g in ["control", "free_delivery"]:
    x = e[e.experiment_group == g]
    rows.append({
        "Group": g,
        "Night orders": x[x.period == "night"].orders.sum() / n_users[g],
        "Night contribution (₹)": x[x.period == "night"].contrib_before_store.sum() / n_users[g],
        "Day + night contribution (₹)": x.contrib_before_store.sum() / n_users[g],
    })
st.dataframe(pd.DataFrame(rows).set_index("Group").style.format("{:.4f}", subset=["Night orders"])
             .format("{:.2f}", subset=["Night contribution (₹)", "Day + night contribution (₹)"]),
             width="stretch")

st.header("What if: fewer night stores")
if include_store:
    n_stores = st.slider("Night stores per city", 1, STORES_NOW, STORES_NOW)
    what_if = night.contrib_before_store.sum() - nights * len(picked) * n_stores * STORE_NIGHT_COST
    st.metric("Night profit or loss for the selection", f"₹{what_if / 1e5:,.2f} L")
    st.caption("Assumes orders and rider cost stay the same with fewer stores. The data cannot show this.")
else:
    st.write("Set the experiment group to All to use this.")
