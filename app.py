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
st.caption("Midnight delivery: burning cash or building a habit? Decision view for the CFO and Growth.")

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

RIDER_NIGHT, PACKAGING = 58, 7  # cost_rider_by_hour.csv (00-03h) and cost_sheet.json
e = data[data.city.isin(picked) & data.date.between(max(start, LAUNCH), end)]  # both groups


def card(col, color, tag, title, text):
    col.markdown(
        f"<div style='border-left:6px solid {color};background:{color}1f;border-radius:10px;"
        f"padding:16px 20px;min-height:150px'><div style='opacity:.7;font-size:.85rem'>{tag}</div>"
        f"<div style='font-size:1.5rem;font-weight:700;margin:4px 0'>{title}</div><div>{text}</div></div>",
        unsafe_allow_html=True)


def waterfall(steps, unit_format):
    """steps: list of (label, value, is_total)."""
    rows, level = [], 0
    for label, value, is_total in steps:
        lo, hi = (0, value) if is_total else (level, level + value)
        level = value if is_total else level + value
        rows.append({"step": label, "from": lo, "to": hi, "value": value, "top": max(lo, hi),
                     "label": unit_format(value), "kind": "up" if value >= 0 else "down"})
    base = alt.Chart(pd.DataFrame(rows)).encode(
        x=alt.X("step:N", sort=None, title=None, axis=alt.Axis(labelAngle=0, labelLimit=220)))
    bars = base.mark_bar(cornerRadius=4).encode(
        y=alt.Y("from:Q", title=None), y2="to:Q",
        color=alt.Color("kind:N", legend=None, scale=alt.Scale(domain=["up", "down"], range=[GAIN, LOSS])),
        tooltip=["step", "label"])
    text = base.mark_text(dy=-10, fontSize=14, fontWeight="bold", color="#9a9a9a").encode(y="top:Q", text="label:N")
    return (bars + text).properties(height=380)


def retention():
    """Weekly return rates written by deeper.py (section D of deeper.md)."""
    try:
        section = open("deeper.md", encoding="utf-8").read().split("## D.")[1].split("```")[0]
    except (OSError, IndexError):
        return None
    rows = []
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip("| ").split("|")]
        if len(cells) == 3 and cells[0].isdigit():
            rows.append({"week": int(cells[0]), "active": float(cells[2])})
    return pd.DataFrame(rows) if rows else None


if night.empty:
    st.info("No night orders in this selection. Night delivery started on 28 Sep.")
    st.stop()

orders = night.orders.sum()
margin = night.contrib_before_store.sum() / orders
per_day = orders / nights
even = len(picked) * STORES_NOW * STORE_NIGHT_COST / margin if margin > 0 else None
ret = retention()

# ---------- verdict ----------
left, right = st.columns(2)
if not include_store:
    st.warning("One experiment group selected: night figures are shown before store cost.")
elif night_result < 0:
    card(left, LOSS, "CFO: “Nights burn cash”", "True, today",
         f"Night delivery lost <b>{lakh(-night_result).lstrip('−')}</b> in this selection, "
         f"<b>{money(night_result / orders)}</b> per order.")
else:
    card(left, GAIN, "CFO: “Nights burn cash”", "Not in this selection",
         f"Night delivery made <b>{lakh(night_result)}</b>.")
card(right, DAY, "Growth: “Nights build a habit”", "Partly true",
     (f"About <b>{ret.active.mean():.0f}%</b> of night customers return in any later week (all cities), "
      "but demand is not growing." if ret is not None else "See the demand trend tab."))

st.write("")
k = st.columns(4)
k[0].container(border=True).metric("Night orders / day", f"{per_day:,.0f}")
k[1].container(border=True).metric("Break-even orders / day", f"{even:,.0f}" if even and include_store else "n/a")
k[2].container(border=True).metric("Contribution / night order",
                                   money((night.contrib_before_store.sum() - store_cost) / orders))
k[3].container(border=True).metric("Contribution / day order",
                                   money(f[f.period == "day"].contrib_before_store.sum()
                                         / max(f[f.period == "day"].orders.sum(), 1)))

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


path_tab, unit_tab, city_tab, habit_tab, test_tab, whatif_tab, all_tab = st.tabs(
    ["🎯 Path to profit", "🧾 Why nights lose", "🏙️ Cities", "📈 Habit", "🧪 Free delivery", "🏬 What if",
     "📋 All metrics"])

with path_tab:
    if include_store:
        n_all = users[users.city.isin(picked)].groupby("experiment_group").users.sum()
        control_night = e[(e.experiment_group == "control") & (e.period == "night")].contrib_before_store.sum()
        fee_gain = control_night / n_all["control"] * n_all.sum() - night.contrib_before_store.sum()
        weak = [c for c in picked if c in ("Hyderabad", "Gurugram")]
        store_gain = len(weak) * 2 * nights * STORE_NIGHT_COST
        st.subheader("Two moves that could turn nights profitable")
        st.altair_chart(waterfall([
            ("Today", night_result / 1e5, True),
            ("End free delivery", fee_gain / 1e5, False),
            ("2 stores in Hyd + Gurugram", store_gain / 1e5, False),
            ("Estimated result", (night_result + fee_gain + store_gain) / 1e5, True),
        ], lambda v: f"{v:+.2f} L"), width="stretch")
        st.caption("₹ lakh over the selected nights. Free delivery effect is estimated from the control group. "
                   "Store saving assumes orders and rider cost stay the same with fewer stores, "
                   "which the data cannot show.")
        st.markdown("**Decision:** 1) End free night delivery now.  2) Trial 2 night stores in Hyderabad and "
                    "Gurugram for 4 weeks.  3) Keep it only if night orders and on-time % hold.")
    else:
        st.write("Set the experiment group to All to see this.")

with unit_tab:
    st.subheader("Where one night order's money goes (₹)")
    steps = [("Net revenue", margin + RIDER_NIGHT + PACKAGING, True), ("Rider", -RIDER_NIGHT, False),
             ("Packaging", -PACKAGING, False)]
    if include_store:
        steps += [("Night store", -store_cost / orders, False), ("Contribution", margin - store_cost / orders, True)]
    else:
        steps += [("Before store cost", margin, True)]
    st.altair_chart(waterfall(steps, lambda v: f"{v:,.2f}"), width="stretch")
    st.caption("Net revenue = 22% of (GMV − discount) + delivery fee.")

with city_tab:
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
        if ret is not None:
            st.markdown("**Do night customers come back?** (all cities and dates, from deeper.py)")
            st.altair_chart(
                alt.Chart(ret).mark_line(point=True, strokeWidth=3, color=GAIN).encode(
                    x=alt.X("week:O", title="Weeks after first night order", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("active:Q", title="% ordering at night again", scale=alt.Scale(domain=[0, 50])),
                    tooltip=["week", "active"],
                ).properties(height=280),
                width="stretch",
            )
            st.caption("A flat line means a steady core of returning customers.")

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

with all_tab:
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

st.divider()
st.download_button("⬇️ Download filtered data (CSV)", f.to_csv(index=False), "zippto_filtered.csv", "text/csv")
