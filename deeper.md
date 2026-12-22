# Zippto Night Owl: does the night business pay?

## A. Per assigned user, by experiment group and period (before and after launch)

| experiment_group | since_launch | period | orders_per_user | contrib_per_user | after_refunds_per_user | avg_delivery_fee |
|---|---|---|---|---|---|---|
| control | False | day | 3.4141 | 333.57 | 299.03 | 15.0 |
| free_delivery | False | day | 3.4076 | 331.4 | 294.91 | 15.0 |
| control | True | day | 3.4213 | 331.54 | 295.8 | 15.0 |
| free_delivery | True | day | 3.4539 | 336.55 | 300.68 | 15.0 |
| control | True | night | 0.6501 | 40.3 | 31.86 | 25.0 |
| free_delivery | True | night | 0.7467 | 27.82 | 18.22 | 0.0 |

```sql
with users as (select experiment_group, count(*) as users from a group by 1),
 t as (select a.experiment_group, x.since_launch, x.period, count(*) as orders,
         sum(x.contrib) as contrib, sum(x.contrib - x.refunded) as contrib_after_refunds,
         avg(x.delivery_fee) as avg_fee
       from x join a using (customer_id) group by 1, 2, 3)
 select experiment_group, since_launch, period,
   round(orders * 1.0 / users, 4) as orders_per_user,
   round(contrib / users, 2) as contrib_per_user,
   round(contrib_after_refunds / users, 2) as after_refunds_per_user,
   round(avg_fee, 2) as avg_delivery_fee
 from t join users using (experiment_group) order by since_launch, period, experiment_group
```

## B. Total contribution per assigned user since launch (day + night)

| experiment_group | orders_per_user | contrib_per_user | after_refunds_per_user |
|---|---|---|---|
| control | 4.0714 | 371.84 | 327.66 |
| free_delivery | 4.2006 | 364.37 | 318.89 |

```sql
select a.experiment_group,
   round(count(x.order_id) * 1.0 / count(distinct a.customer_id), 4) as orders_per_user,
   round(sum(x.contrib) / count(distinct a.customer_id), 2) as contrib_per_user,
   round(sum(x.contrib - x.refunded) / count(distinct a.customer_id), 2) as after_refunds_per_user
 from a left join x on x.customer_id = a.customer_id and x.since_launch
 group by 1 order by 1
```

## C. Weekly night trend

| week_start | night_orders_per_day | night_customers | contrib_before_store_cost |
|---|---|---|---|
| 2026-09-28 | 564.0 | 3191 | 46.32 |
| 2026-10-05 | 538.0 | 3128 | 49.31 |
| 2026-10-12 | 542.0 | 3099 | 48.53 |
| 2026-10-19 | 509.0 | 2989 | 48.54 |
| 2026-10-26 | 505.0 | 2961 | 49.09 |
| 2026-11-02 | 520.0 | 3031 | 49.42 |
| 2026-11-09 | 510.0 | 2932 | 48.62 |
| 2026-11-16 | 505.0 | 2959 | 50.08 |

```sql
select cast(date_trunc('week', ts_ist) as date) as week_start,
   round(count(*) / 7.0, 0) as night_orders_per_day,
   count(distinct customer_id) as night_customers,
   round(avg(contrib), 2) as contrib_before_store_cost
 from x where since_launch and period = 'night' group by 1 order by 1
```

## D. Habit: % of night customers ordering at night again N weeks after their first night order

| weeks_after_first | eligible_customers | active_pct |
|---|---|---|
| 1 | 8793 | 32.64 |
| 2 | 8504 | 32.08 |
| 3 | 8098 | 31.88 |
| 4 | 7496 | 31.47 |
| 5 | 6626 | 31.62 |
| 6 | 5233 | 31.97 |
| 7 | 3191 | 31.81 |

```sql
with n as (select distinct customer_id,
     date_diff('day', date '2026-09-28', cast(ts_ist as date)) // 7 as wk
   from x where since_launch and period = 'night'),
 f as (select customer_id, min(wk) as first_wk from n group by 1),
 offsets as (select unnest(range(1, 8)) as k)
 select k as weeks_after_first, count(*) as eligible_customers,
   round(100.0 * count(n.customer_id) / count(*), 2) as active_pct
 from f join offsets on f.first_wk + k <= 7
 left join n on n.customer_id = f.customer_id and n.wk = f.first_wk + k
 group by k order by k
```