"""Shrinks clean_orders.csv into two small files for the dashboard.
Run after analysis.py:  python make_dashboard_data.py <data_folder>
"""
import sys
from pathlib import Path

import duckdb

data = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
con = duckdb.connect()


def load(name, path):
    p = Path(path).as_posix().replace("'", "''")
    con.execute(f"create table {name} as select * from read_csv('{p}', header=true)")


load("o", "clean_orders.csv")
load("a", data / "experiment_assignment.csv")
load("c", data / "customers.csv")

con.execute("""copy (
  select cast(ts_ist as date) as date, o.city, period,
    coalesce(a.experiment_group, 'unassigned') as experiment_group,
    count(*) as orders,
    sum(gmv) as gmv,
    sum(refunded) as refunded,
    count(delivered_minutes) as timed_orders,
    count(*) filter (where delivered_minutes <= promised_minutes) as on_time,
    sum(0.22 * (gmv - discount) + delivery_fee - rider_cost - 7) as contrib_before_store
  from o left join a using (customer_id)
  group by 1, 2, 3, 4 order by 1, 2, 3, 4
) to 'dashboard_data.csv' (header)""")

con.execute("""copy (
  select c.city, a.experiment_group, count(*) as users
  from a join c using (customer_id) group by 1, 2 order by 1, 2
) to 'dashboard_users.csv' (header)""")

print(con.execute("select count(*) from 'dashboard_data.csv'").fetchone()[0], "rows written")
print(con.execute("select * from 'dashboard_users.csv'").df())
