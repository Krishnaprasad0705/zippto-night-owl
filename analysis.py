"""Zippto Night Owl: cleaning + the 12 business questions.

Usage:  pip install duckdb
        python analysis.py <data_folder>      # folder holding orders.csv and the other files
Writes: answers.md and clean_orders.csv (input for the dashboard)
"""
import json
import sys
from pathlib import Path

import duckdb

data = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
cost = json.loads((data / "cost_sheet.json").read_text())
MARGIN = cost["gross_margin_on_goods"]
PACK = cost["packaging_cost_per_order"]
STORE_NIGHT = cost["night_store_cost_per_store_per_night_inr"]

con = duckdb.connect()


def load(name, file):
    path = (data / file).as_posix().replace("'", "''")
    con.execute(f"create table {name} as select * from read_csv('{path}', header=true, all_varchar=true)")


load("raw", "orders.csv")
load("stores", "stores.csv")
load("rider_cost", "cost_rider_by_hour.csv")
load("assignment", "experiment_assignment.csv")

# ---------- cleaning ----------
# legacy 'Z' stamps are UTC (+5:30 to get IST); everything else is already IST.
# City comes from the store dimension, which removes all spelling variants.
con.execute("""
create table typed as
select
  trim(order_id)                                as order_id,
  regexp_replace(trim(order_id), '-R$', '')     as base_order_id,
  trim(customer_id)                             as customer_id,
  trim(r.store_id)                              as store_id,
  s.city                                        as city,
  trim(r.city)                                  as raw_city,
  upper(trim(status))                           as status,
  upper(trim(created_at)) like '%Z'             as is_utc,
  case when upper(trim(created_at)) like '%Z'
       then try_strptime(rtrim(upper(trim(created_at)), 'Z'),
                         ['%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S']) + interval 330 minute
       else try_strptime(trim(created_at),
                         ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M',
                          '%m/%d/%Y %H:%M', '%m/%d/%Y %H:%M:%S'])
  end                                           as ts_ist,
  cast(gmv as double)                           as gmv,
  coalesce(try_cast(discount as double), 0)     as discount,
  coalesce(try_cast(delivery_fee as double), 0) as delivery_fee,
  nullif(trim(promo_code), '')                  as promo_code,
  try_cast(promised_minutes as double)          as promised_minutes,
  try_cast(delivered_minutes as double)         as delivered_minutes,
  upper(trim(is_test)) in ('TRUE', '1')         as is_test
from raw r left join stores s on trim(r.store_id) = s.store_id
""")

con.execute("""
create table dedup as
select * from typed
qualify row_number() over (partition by order_id order by ts_ist, raw_city) = 1
""")

con.execute("""
create table orders as
with refunds as (
  select base_order_id, sum(abs(gmv)) as refunded
  from dedup where status = 'REFUNDED' and not is_test group by 1
)
select d.*,
  coalesce(f.refunded, 0)                      as refunded,
  ts_ist >= timestamp '2026-09-28 00:00:00'    as since_launch,
  case when hour(ts_ist) < 4 then 'night' else 'day' end as period,
  cast(c.rider_cost_per_order as double)       as rider_cost
from dedup d
left join refunds f on d.order_id = f.base_order_id
left join rider_cost c on cast(c.hour as int) = hour(d.ts_ist)
where d.status = 'DELIVERED' and not d.is_test
""")

# Nights run from launch to the last date in the data, inclusive.
con.execute("""
create table nights as
select date_diff('day', date '2026-09-28', max(cast(ts_ist as date))) + 1 as n from orders
""")
con.execute("""
create table city_store_cost as
select city, count(*) * (select n from nights) * ? as store_cost
from stores where upper(night_enabled) = 'TRUE' group by city
""", [STORE_NIGHT])

# Contribution before night store cost, per order (formula from cost_sheet.json).
con.execute(f"""
create view since as
select *, {MARGIN} * (gmv - discount) + delivery_fee - rider_cost - {PACK} as contrib
from orders where since_launch
""")

# ---------- the 12 questions ----------
Q = {
"1. Delivered orders after cleaning":
"select count(*) as delivered_orders from orders",

"2. Net GMV by city since launch":
"""select city, round(sum(gmv), 2) as gmv, round(sum(refunded), 2) as refunds,
          round(sum(gmv - refunded), 2) as net_gmv
   from since group by city order by net_gmv desc""",

"3. Night share of orders since launch (%)":
"select round(100.0 * count(*) filter (where period = 'night') / count(*), 2) as night_share_pct from since",

"4. Average order value since launch":
"select period, round(avg(gmv), 2) as aov from since group by period order by period",

"5. On-time % since launch":
"""select period, round(100.0 * avg(case when delivered_minutes <= promised_minutes then 1 else 0 end), 2) as on_time_pct
   from since where delivered_minutes is not null group by period order by period""",

"6. Contribution margin per order since launch":
"""select period, count(*) as orders,
     round((sum(contrib) - case when period = 'night'
            then (select sum(store_cost) from city_store_cost) else 0 end) / count(*), 2) as cm_per_order,
     round((sum(contrib - refunded) - case when period = 'night'
            then (select sum(store_cost) from city_store_cost) else 0 end) / count(*), 2) as cm_if_refunds_deducted
   from since group by period order by period""",

"7. Night contribution per order by city (worst first)":
"""select s.city, count(*) as night_orders,
     round((sum(s.contrib) - any_value(c.store_cost)) / count(*), 2) as night_cm_per_order
   from since s join city_store_cost c using (city)
   where period = 'night' group by s.city order by night_cm_per_order""",

"8. Night repeat rate (%)":
"""select count(*) as night_customers,
     round(100.0 * count(*) filter (where n >= 2) / count(*), 2) as repeat_pct
   from (select customer_id, count(*) as n from since where period = 'night' group by 1)""",

"9. Refund rate since launch (% of GMV)":
"select period, round(100 * sum(refunded) / sum(gmv), 3) as refund_rate_pct from since group by period order by period",

"10. Duplicate order rows removed":
"select (select count(*) from typed) - (select count(*) from dedup) as duplicate_rows",

"11. Raw rows stamped in UTC":
"select count(*) filter (where is_utc) as utc_rows from typed",

"12. Night orders per assigned user since launch":
"""with per_group as (
     select a.experiment_group, count(distinct a.customer_id) as users, count(o.order_id) as night_orders
     from assignment a
     left join since o on o.customer_id = a.customer_id and o.period = 'night'
     group by 1)
   select *, round(night_orders * 1.0 / users, 4) as per_user,
     round(100 * ((night_orders * 1.0 / users) /
       max(case when experiment_group = 'control' then night_orders * 1.0 / users end) over () - 1), 2) as lift_vs_control_pct
   from per_group order by experiment_group""",
}

# ---------- sanity checks (read these before trusting the answers) ----------
CHECKS = {
"Row counts": "select count(*) as raw_rows, count(*) filter (where is_test) as test_rows from typed",
"Statuses": "select status, count(*) as row_count from typed group by 1 order by 2 desc",
"Unparsed timestamps (must be 0)": "select count(*) as bad from typed where ts_ist is null",
"Unknown stores (must be 0)": "select count(*) as bad from typed where city is null",
"City spellings in raw data": "select raw_city, city, count(*) as row_count from typed group by 1, 2 order by 2, 3 desc",
"Order IDs whose copies disagree on amount or status":
    "select count(*) as ids from (select order_id from typed group by 1 having count(distinct (gmv, status)) > 1)",
"Refunds with no delivered order":
    """select count(*) as orphan_refunds from dedup d where status = 'REFUNDED' and not is_test
       and not exists (select 1 from orders o where o.order_id = d.base_order_id)""",
"Timezone check: promised minutes by period (15 should mean night)":
    "select period, promised_minutes, count(*) as orders from since group by 1, 2 order by 1, 2",
"Data range and night count": "select min(ts_ist) as first, max(ts_ist) as last, (select n from nights) as nights from orders",
}


def table(sql):
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in cur.fetchall()]
    return "\n".join(lines)


out = ["# Zippto Night Owl: answers"]
for title, sql in Q.items():
    out += [f"\n## {title}\n", table(sql), f"\n```sql\n{sql}\n```"]
out.append("\n# Sanity checks")
for title, sql in CHECKS.items():
    out += [f"\n## {title}\n", table(sql)]

Path("answers.md").write_text("\n".join(out), encoding="utf-8")
con.execute("copy orders to 'clean_orders.csv' (header)")

print("\n".join(line for line in out if not line.startswith("\n```sql")))
