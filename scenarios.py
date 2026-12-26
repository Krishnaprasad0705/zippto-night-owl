"""Break-even and the CFO memo scenarios.  Run after analysis.py:  python scenarios.py ."""
import sys
from pathlib import Path

import duckdb

data = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
con = duckdb.connect()
con.execute("create table o as select * from read_csv('clean_orders.csv', header=true)")
path = (data / "experiment_assignment.csv").as_posix().replace("'", "''")
con.execute(f"create table a as select * from read_csv('{path}', header=true)")
con.execute("""create view n as
  select customer_id, city, 0.22 * (gmv - discount) + delivery_fee - rider_cost - 7 as contrib
  from o where since_launch and period = 'night'""")

NIGHTS, STORES, COST = 56, 16, 2300  # 28 Sep to 22 Nov; 4 night stores in each of 4 cities
store_cost = NIGHTS * STORES * COST

orders, before = con.execute("select count(*), sum(contrib) from n").fetchone()
per_order = before / orders
users = con.execute("select count(*) from a").fetchone()[0]
per_user = dict(con.execute("""select a.experiment_group, coalesce(sum(n.contrib), 0) / count(distinct a.customer_id)
  from a left join n using (customer_id) group by 1""").fetchall())
two_cities = con.execute("""select sum(contrib) - ? * count(distinct city) from n
  where city in ('Hyderabad', 'Gurugram')""", [NIGHTS * 4 * COST]).fetchone()[0] or 0
saved = NIGHTS * 2 * 2 * COST  # 2 fewer stores in each of 2 cities

lakh = lambda v: f"{v / 1e5:+.2f}"
no_free = per_user["control"] * users - store_cost
rows = [
    ("Night contribution per order before store cost (Rs)", f"{per_order:.2f}"),
    ("Night store cost per order (Rs)", f"{store_cost / orders:.2f}"),
    ("Break-even night orders per day", f"{STORES * COST / per_order:.0f}"),
    ("Actual night orders per day", f"{orders / NIGHTS:.0f}"),
    ("Hyderabad + Gurugram share of night loss (%)", f"{100 * two_cities / (before - store_cost):.0f}"),
    ("Free delivery for all (Rs lakh)", lakh(per_user["free_delivery"] * users - store_cost)),
    ("Today, free for half (Rs lakh)", lakh(before - store_cost)),
    ("No free delivery (Rs lakh)", lakh(no_free)),
    ("No free delivery, 2 stores each in Hyderabad and Gurugram (Rs lakh)", lakh(no_free + saved)),
]
out = ["# Break-even and scenarios (8 weeks)", "", "| Measure | Value |", "|---|---|"]
out += [f"| {k} | {v} |" for k, v in rows]
out += ["", "The last scenario assumes orders and rider cost stay the same with fewer stores."]
Path("scenarios.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
