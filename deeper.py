"""Does free night delivery pay, and is there a habit?  Run after analysis.py:  python deeper.py ."""
import sys
from pathlib import Path

import duckdb

data = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
con = duckdb.connect()
con.execute("create table o as select * from read_csv('clean_orders.csv', header=true)")
path = (data / "experiment_assignment.csv").as_posix().replace("'", "''")
con.execute(f"create table a as select * from read_csv('{path}', header=true)")
# Same formula as analysis.py, before night store cost (which does not depend on the group).
con.execute("""create view x as select *,
  0.22 * (gmv - discount) + delivery_fee - rider_cost - 7 as contrib from o""")

Q = {
"A. Per assigned user, by experiment group and period (before and after launch)":
"""with users as (select experiment_group, count(*) as users from a group by 1),
 t as (select a.experiment_group, x.since_launch, x.period, count(*) as orders,
         sum(x.contrib) as contrib, sum(x.contrib - x.refunded) as contrib_after_refunds,
         avg(x.delivery_fee) as avg_fee
       from x join a using (customer_id) group by 1, 2, 3)
 select experiment_group, since_launch, period,
   round(orders * 1.0 / users, 4) as orders_per_user,
   round(contrib / users, 2) as contrib_per_user,
   round(contrib_after_refunds / users, 2) as after_refunds_per_user,
   round(avg_fee, 2) as avg_delivery_fee
 from t join users using (experiment_group) order by since_launch, period, experiment_group""",

"B. Total contribution per assigned user since launch (day + night)":
"""select a.experiment_group,
   round(count(x.order_id) * 1.0 / count(distinct a.customer_id), 4) as orders_per_user,
   round(sum(x.contrib) / count(distinct a.customer_id), 2) as contrib_per_user,
   round(sum(x.contrib - x.refunded) / count(distinct a.customer_id), 2) as after_refunds_per_user
 from a left join x on x.customer_id = a.customer_id and x.since_launch
 group by 1 order by 1""",

"C. Weekly night trend":
"""select cast(date_trunc('week', ts_ist) as date) as week_start,
   round(count(*) / 7.0, 0) as night_orders_per_day,
   count(distinct customer_id) as night_customers,
   round(avg(contrib), 2) as contrib_before_store_cost
 from x where since_launch and period = 'night' group by 1 order by 1""",

"D. Habit: % of night customers ordering at night again N weeks after their first night order":
"""with n as (select distinct customer_id,
     date_diff('day', date '2026-09-28', cast(ts_ist as date)) // 7 as wk
   from x where since_launch and period = 'night'),
 f as (select customer_id, min(wk) as first_wk from n group by 1),
 offsets as (select unnest(range(1, 8)) as k)
 select k as weeks_after_first, count(*) as eligible_customers,
   round(100.0 * count(n.customer_id) / count(*), 2) as active_pct
 from f join offsets on f.first_wk + k <= 7
 left join n on n.customer_id = f.customer_id and n.wk = f.first_wk + k
 group by k order by k""",
}

out = ["# Zippto Night Owl: does the night business pay?"]
for title, sql in Q.items():
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    rows = ["| " + " | ".join(str(v) for v in r) + " |" for r in cur.fetchall()]
    out += [f"\n## {title}\n", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols), *rows,
            f"\n```sql\n{sql}\n```"]
Path("deeper.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(line for line in out if not line.startswith("\n```sql")))
