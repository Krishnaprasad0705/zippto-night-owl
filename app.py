import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st

LAUNCH = dt.date(2026, 9, 28)
STORE_NIGHT_COST = 2300
STORES_NOW = 4  # night-enabled stores per city
LOSS, GAIN, NIGHT, DAY = "#e5484d", "#30a46c", "#7c66dc", "#f5a623"

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")


@st.cache_data
def load():
    d = pd.read_csv("dashboard_data.csv", parse_dates=["date"])
    d["date"] = d["date"].dt.date
    return d, pd.read_csv("dashboard_users.csv")


def money(v, digits=2):
    return f"{'−' if v < 0 else ''}₹{abs(v):,.{digits}f}"


def lakh(v):
    return money(v / 1e5) + " lakh"


data, users = load()
cities = sorted(data.city.unique())

with st.sidebar:
    st.header("🔍 Filters")
    picked = st.multiselect("City", cities, default=cities)
    first, last = data.date.min(), data.date.max()
    dates = st.date_input("Order dates (IST)", (max(LAUNCH, first), last), min_value=first, max_value=last)
    group = st.selectbox("Experiment group", ["All", "free_delivery", "control"])
    st.caption("Night = 00:00 to 04:00 IST. Night delivery launched on 28 Sep 2026.")

st.title("🦉 Zippto Night Owl")
st.caption("Is midnight delivery burning cash or building a habit?")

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
include_store = group == "All"  # store cost cannot be split between experiment groups
store_cost = nights * len(picked) * STORES_NOW * STORE_NIGHT_COST if include_store else 0
night = f[(f.period == "night") & (f.date >= LAUNCH)]
night_result = night.contrib_before_store.sum() - store_cost

# ---------- headline ----------
if night.empty:
    st.info("No night orders in this selection. Night delivery started on 28 Sep.")
elif not include_store:
    st.warning("One experiment group selected: night figures are shown before store cost.")
elif night_result < 0:
    st.error(f"**Nights are losing money:** {lakh(night_result)} for this selection.", icon="🔻")
else:
    st.success(f"**Nights are profitable:** {lakh(night_result)} for this selection.", icon="✅")


def stats(period):
    p = f[f.period == period]
    if p.empty or not p.orders.sum():
        return None
    contrib = p.contrib_before_store.sum() - (store_cost if period == "night" else 0)
    return {
        "Orders": f"{p.orders.sum():,.0f}",
        "Net GMV": lakh(p.gmv.sum() - p.refunded.sum()),
        "Avg order value": money(p.gmv.sum() / p.orders.sum()),
        "On time": f"{100 * p.on_time.sum() / p.timed_orders.sum():.2f}%",
        "Refund rate": f"{100 * p.refunded.sum() / p.gmv.sum():.2f}%",
        "Contribution / order": money(contrib / p.orders.sum()),
    }


for period, title in [("night", "🌙 Night"), ("day", "☀️ Day")]:
    s = stats(period)
    st.subheader(title)
    if s is None:
        st.write("No orders.")
        continue
    items = list(s.items())
    for row in (items[:3], items[3:]):
        for col, (label, value) in zip(st.columns(3), row):
            col.container(border=True).metric(label, value)

profit_tab, habit_tab, test_tab, whatif_tab = st.tabs(
    ["💰 Profit by city", "📈 Demand trend", "🧪 Free delivery test", "🏬 What if"])

with profit_tab:
    if night.empty:
        st.write("No night orders in this selection.")
    else:
        by_city = night.groupby("city")[["orders", "contrib_before_store"]].sum().reset_index()
        city_cost = nights * STORES_NOW * STORE_NIGHT_COST if include_store else 0
        by_city["per_order"] = (by_city.contrib_before_store - city_cost) / by_city.orders
        base = alt.Chart(by_city).encode(
            y=alt.Y("city:N", sort="x", title=None),
            x=alt.X("per_order:Q", title="Contribution per night order (₹)"),
            tooltip=["city", "orders", alt.Tooltip("per_order:Q", format=".2f", title="₹ per order")],
        )
        bars = base.mark_bar(cornerRadius=4).encode(
            color=alt.condition("datum.per_order < 0", alt.value(LOSS), alt.value(GAIN)))
        st.altair_chart(bars.properties(height=260), width="stretch")
        st.caption("Red = each night order loses money. Green = it earns.")

    split = f.groupby(["city", "period"]).orders.sum().reset_index()
    st.markdown("**Orders by city, day and night**")
    st.altair_chart(
        alt.Chart(split).mark_bar().encode(
            x=alt.X("city:N", title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("orders:Q", title="Orders"),
            color=alt.Color("period:N", title=None,
                            scale=alt.Scale(domain=["day", "night"], range=[DAY, NIGHT])),
            tooltip=["city", "period", alt.Tooltip("orders:Q", format=",")],
        ).properties(height=300),
        width="stretch",
    )

with habit_tab:
    if night.empty:
        st.write("No night orders in this selection.")
    else:
        w = night.copy()
        w["week"] = [d - dt.timedelta(days=d.weekday()) for d in w.date]
        weekly = w.groupby("week")[["orders", "contrib_before_store"]].sum()
        weekly["days"] = [sum(max(start, LAUNCH) <= wk + dt.timedelta(i) <= end for i in range(7))
                          for wk in weekly.index]
        weekly["per_day"] = weekly.orders / weekly.days
        weekly = weekly.reset_index()
        weekly["week"] = pd.to_datetime(weekly.week)
        line = alt.Chart(weekly).mark_line(point=True, strokeWidth=3, color=NIGHT).encode(
            x=alt.X("week:T", title="Week starting", axis=alt.Axis(format="%d %b")),
            y=alt.Y("per_day:Q", title="Night orders per day", scale=alt.Scale(zero=True)),
            tooltip=[alt.Tooltip("week:T", format="%d %b"), alt.Tooltip("per_day:Q", format=".0f", title="Orders/day")],
        )
        chart = line
        margin = night.contrib_before_store.sum() / night.orders.sum()
        if include_store and margin > 0:
            even = len(picked) * STORES_NOW * STORE_NIGHT_COST / margin
            rule = alt.Chart(pd.DataFrame({"y": [even]})).mark_rule(strokeDash=[6, 4], color=LOSS, size=2).encode(y="y:Q")
            chart = line + rule
            st.caption(f"Dashed red line: break-even at about {even:,.0f} night orders a day.")
        st.altair_chart(chart.properties(height=360), width="stretch")

with test_tab:
    st.caption("Per assigned user since launch. Uses the city and date filters. Contribution is before night store cost.")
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
    table = pd.DataFrame(rows)
    for col, measure in zip(st.columns(3), table.columns[1:]):
        col.markdown(f"**{measure}**")
        col.altair_chart(
            alt.Chart(table).mark_bar(cornerRadius=4).encode(
                x=alt.X("Group:N", title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y(f"{measure}:Q", title=None),
                color=alt.Color("Group:N", legend=None,
                                scale=alt.Scale(domain=["control", "free_delivery"], range=["#8b8d98", NIGHT])),
                tooltip=["Group", alt.Tooltip(f"{measure}:Q", format=".4f")],
            ).properties(height=280),
            width="stretch",
        )
    st.dataframe(table.set_index("Group"), width="stretch")

with whatif_tab:
    if include_store and not night.empty:
        n_stores = st.slider("Night stores per city", 1, STORES_NOW, STORES_NOW)
        what_if = night.contrib_before_store.sum() - nights * len(picked) * n_stores * STORE_NIGHT_COST
        a, b = st.columns(2)
        a.container(border=True).metric("Night profit or loss", lakh(what_if))
        b.container(border=True).metric("Change from today", lakh(what_if - night_result))
        st.caption("Assumes orders and rider cost stay the same with fewer stores. The data cannot show this.")
    else:
        st.write("Set the experiment group to All, with dates after launch, to use this.")

st.divider()
st.download_button("⬇️ Download filtered data (CSV)", f.to_csv(index=False), "zippto_filtered.csv", "text/csv")
