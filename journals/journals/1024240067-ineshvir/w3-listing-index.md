# Week 3 : The Default Gig Listing Scanned the Whole Table

# A Composite Index

## Error:

`EXPLAIN ANALYZE` of the board's default query on 20,000
synthetic gigs, without a suitable index:

```
Limit  (actual time=3.198..3.200 rows=12)
  ->  Sort  Sort Key: created_at DESC  Sort Method: top-N heapsort
        ->  Seq Scan on gigs  (actual time=0.008..2.659 rows=4001)
              Filter: (state = 'OPEN'::gig_state)
              Rows Removed by Filter: 16000
Execution Time: 3.216 ms
```

## Relevant Context

The board shows the newest open gigs first:

``` sql
SELECT id, title FROM gigs WHERE state = 'OPEN'
ORDER BY created_at DESC LIMIT 12;
```

Indexes on `poster_id` and `category` existed, but
neither helps this query.

## Key Observation

PostgreSQL read every row, threw away 16,000, and sorted
the rest, only to return twelve.  The cost grows with the
table even though the page size is fixed.

## Solution

Migration `0001` adds an index that matches both the
filter and the sort order:

``` python
op.execute("CREATE INDEX ix_gigs_state_created_at ON gigs (state, created_at DESC)")
```

The same query becomes an index scan that stops after
twelve rows:

```
Limit  (actual time=0.014..0.020 rows=12)
  ->  Index Scan using ix_gigs_state_created_at on gigs
        Index Cond: (state = 'OPEN'::gig_state)
Execution Time: 0.042 ms
```

**Because**

The index stores open gigs already in newest-first order,
so the first page is read directly with no sort (NFR-3).
