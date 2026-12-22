# Zippto Night Owl: answers

## 1. Delivered orders after cleaning

| delivered_orders |
|---|
| 316981 |

```sql
select count(*) as delivered_orders from orders
```

## 2. Net GMV by city since launch

| city | gmv | refunds | net_gmv |
|---|---|---|---|
| Bengaluru | 32768928.7 | 645156.96 | 32123771.74 |
| Mumbai | 29750190.0 | 586162.51 | 29164027.49 |
| Gurugram | 17351666.92 | 334294.26 | 17017372.66 |
| Hyderabad | 17133019.82 | 317167.3 | 16815852.52 |

```sql
select city, round(sum(gmv), 2) as gmv, round(sum(refunded), 2) as refunds,
          round(sum(gmv - refunded), 2) as net_gmv
   from since group by city order by net_gmv desc
```

## 3. Night share of orders since launch (%)

| night_share_pct |
|---|
| 16.89 |

```sql
select round(100.0 * count(*) filter (where period = 'night') / count(*), 2) as night_share_pct from since
```

## 4. Average order value since launch

| period | aov |
|---|---|
| day | 575.3 |
| night | 475.08 |

```sql
select period, round(avg(gmv), 2) as aov from since group by period order by period
```

## 5. On-time % since launch

| period | on_time_pct |
|---|---|
| day | 66.58 |
| night | 80.31 |

```sql
select period, round(100.0 * avg(case when delivered_minutes <= promised_minutes then 1 else 0 end), 2) as on_time_pct
   from since where delivered_minutes is not null group by period order by period
```

## 6. Contribution margin per order since launch

| period | orders | cm_per_order | cm_if_refunds_deducted |
|---|---|---|---|
| day | 144383 | 97.17 | 86.76 |
| night | 29343 | -21.52 | -34.44 |

```sql
select period, count(*) as orders,
     round((sum(contrib) - case when period = 'night'
            then (select sum(store_cost) from city_store_cost) else 0 end) / count(*), 2) as cm_per_order,
     round((sum(contrib - refunded) - case when period = 'night'
            then (select sum(store_cost) from city_store_cost) else 0 end) / count(*), 2) as cm_if_refunds_deducted
   from since group by period order by period
```

## 7. Night contribution per order by city (worst first)

| city | night_orders | night_cm_per_order |
|---|---|---|
| Hyderabad | 5061 | -52.14 |
| Gurugram | 5239 | -50.65 |
| Mumbai | 8973 | -9.41 |
| Bengaluru | 10070 | -1.77 |

```sql
select s.city, count(*) as night_orders,
     round((sum(s.contrib) - any_value(c.store_cost)) / count(*), 2) as night_cm_per_order
   from since s join city_store_cost c using (city)
   where period = 'night' group by s.city order by night_cm_per_order
```

## 8. Night repeat rate (%)

| night_customers | repeat_pct |
|---|---|
| 8968 | 85.72 |

```sql
select count(*) as night_customers,
     round(100.0 * count(*) filter (where n >= 2) / count(*), 2) as repeat_pct
   from (select customer_id, count(*) as n from since where period = 'night' group by 1)
```

## 9. Refund rate since launch (% of GMV)

| period | refund_rate_pct |
|---|---|
| day | 1.81 |
| night | 2.719 |

```sql
select period, round(100 * sum(refunded) / sum(gmv), 3) as refund_rate_pct from since group by period order by period
```

## 10. Duplicate order rows removed

| duplicate_rows |
|---|
| 3702 |

```sql
select (select count(*) from typed) - (select count(*) from dedup) as duplicate_rows
```

## 11. Raw rows stamped in UTC

| utc_rows |
|---|
| 102224 |

```sql
select count(*) filter (where is_utc) as utc_rows from typed
```

## 12. Night orders per assigned user since launch

| experiment_group | users | night_orders | per_user | lift_vs_control_pct |
|---|---|---|---|---|
| control | 20902 | 13589 | 0.6501 | 0.0 |
| free_delivery | 21098 | 15754 | 0.7467 | 14.85 |

```sql
with per_group as (
     select a.experiment_group, count(distinct a.customer_id) as users, count(o.order_id) as night_orders
     from assignment a
     left join since o on o.customer_id = a.customer_id and o.period = 'night'
     group by 1)
   select *, round(night_orders * 1.0 / users, 4) as per_user,
     round(100 * ((night_orders * 1.0 / users) /
       max(case when experiment_group = 'control' then night_orders * 1.0 / users end) over () - 1), 2) as lift_vs_control_pct
   from per_group order by experiment_group
```

# Sanity checks

## Row counts

| raw_rows | test_rows |
|---|---|
| 340249 | 917 |

## Statuses

| status | row_count |
|---|---|
| DELIVERED | 321328 |
| REFUNDED | 10128 |
| CANCELLED | 8793 |

## Unparsed timestamps (must be 0)

| bad |
|---|
| 0 |

## Unknown stores (must be 0)

| bad |
|---|
| 0 |

## City spellings in raw data

| raw_city | city | row_count |
|---|---|---|
| Bengaluru | Bengaluru | 80300 |
| bengaluru | Bengaluru | 11624 |
| Bangalore | Bengaluru | 11578 |
| BLR | Bengaluru | 11501 |
| Gurugram | Gurugram | 42640 |
| Gurgaon | Gurugram | 9228 |
| gurugram | Gurugram | 9088 |
| Hyderabad | Hyderabad | 42111 |
| hyderabad | Hyderabad | 9041 |
| Hyd | Hyderabad | 9035 |
| Mumbai | Mumbai | 72839 |
| Bombay | Mumbai | 15687 |
| mumbai | Mumbai | 15577 |

## Order IDs whose copies disagree on amount or status

| ids |
|---|
| 0 |

## Refunds with no delivered order

| orphan_refunds |
|---|
| 0 |

## Timezone check: promised minutes by period (15 should mean night)

| period | promised_minutes | orders |
|---|---|---|
| day | 10.0 | 144383 |
| night | 15.0 | 29343 |

## Data range and night count

| first | last | nights |
|---|---|---|
| 2026-08-03 06:00:31 | 2026-11-22 23:59:33 | 56 |