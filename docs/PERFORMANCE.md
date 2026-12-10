# Performance

All numbers on this page were produced by [`scripts/perf_benchmark.py`](../scripts/perf_benchmark.py) and
copied from its output; none are estimated. Re-run it to reproduce them on your own machine
(`python scripts/perf_benchmark.py --rows 200000`).

## Method

* **Dataset:** 200,000 synthetic listings (123,538 `ACTIVE`) across 40 localities around Gurugram,
  generated with `generate_series()`. Prices are skewed towards the low end, a small share of descriptions
  contain rare phrases, and coordinates are scattered within a few km of each locality. It is *synthetic data*:
  absolute timings on your data will differ, the relative effect of the indexes is what matters here.
* **Schema:** the real Alembic migration of the property service, so the table, generated columns and
  index DDL are identical to what ships.
* **Before:** every secondary index on `properties` dropped (primary key only), `ANALYZE` run.
* **After:** the indexes in `services/property/app/db_indexes.py` (plus the plain `created_at` index from the
  migration) created, `ANALYZE` run.
* **Measurement:** `EXPLAIN (ANALYZE, BUFFERS)` execution time (server side, excludes network), one discarded
  warm-up run, then the **median of 7 runs**. JIT disabled. Data is fully cached after warm-up,
  so the gap on a cold cache would be larger, not smaller.
* **Environment:** PostgreSQL 16.16 (Ubuntu 16.16-0ubuntu0.24.04.1), PostGIS 3.4.2, 4 vCPU, Linux 6.18.44-fc-v1478, measured on 2026-12-10.
  This is a shared sandbox container, not tuned hardware: treat timings as indicative.

## Results

| Query | Without indexes | With indexes | Speed-up | Plan before | Plan after |
|---|---:|---:|---:|---|---|
| Filter by locality and price range, cheapest first | 42.95 ms | 0.05 ms | **894.9×** | Seq Scan | Index Scan on idx_properties_locality_price |
| 3-bedroom sale listings under 2 crore | 40.05 ms | 0.04 ms | **1,112.4×** | Seq Scan | Index Scan on idx_properties_bedrooms_price |
| Newest active listings (default sort) | 38.40 ms | 0.01 ms | **3,200.1×** | Seq Scan | Index Scan on idx_properties_active_newest |
| Full-text search: “swimming pool” | 32.28 ms | 0.63 ms | **51.3×** | Seq Scan | Bitmap Heap Scan, Bitmap Index Scan on idx_properties_search_vector |
| Homes within 2 km of a point, nearest first (PostGIS) | 81.22 ms | 16.74 ms | **4.9×** | Seq Scan | Bitmap Heap Scan, Bitmap Index Scan on idx_properties_location, Bitmap Index Scan on idx_properties_listing_status |
| An agent's active listings (agent console) | 0.62 ms | 0.02 ms | **28.3×** | Seq Scan | Index Scan on idx_properties_agent |
| Page 5,001 of price-sorted results using OFFSET | 324 ms | 311 ms | **1.0×** | Seq Scan | Seq Scan |
| The same page using a keyset (cursor) condition | 39.56 ms | 0.02 ms | **1,977.9×** | Seq Scan | Index Scan on idx_properties_active_price |

## Index set

```sql
CREATE INDEX idx_properties_locality_price ON properties (locality_id, price);
CREATE INDEX idx_properties_listing_status ON properties (listing_type, status);
CREATE INDEX idx_properties_bedrooms_price ON properties (bedrooms, price);
CREATE INDEX idx_properties_location ON properties USING GIST (location);
CREATE INDEX idx_properties_search_vector ON properties USING GIN (search_vector);
CREATE INDEX idx_properties_active_newest ON properties (created_at DESC, id DESC) WHERE status = 'ACTIVE';
CREATE INDEX idx_properties_active_price ON properties (price, id) WHERE status = 'ACTIVE';
CREATE INDEX idx_properties_agent ON properties (agent_id, status);
CREATE INDEX ix_properties_created ON properties (created_at);
```

Size of the table heap: 142.1 MB.

| Index | Size |
|---|---:|
| `idx_properties_locality_price` | 9.5 MB |
| `idx_properties_listing_status` | 1.4 MB |
| `idx_properties_bedrooms_price` | 6.0 MB |
| `idx_properties_location` | 13.9 MB |
| `idx_properties_search_vector` | 15.4 MB |
| `idx_properties_active_newest` | 4.8 MB |
| `idx_properties_active_price` | 5.9 MB |
| `idx_properties_agent` | 1.4 MB |
| `ix_properties_created` | 4.3 MB |

## Reading the results

* **Composite B-tree indexes** (`locality_id, price`; `bedrooms, price`) let the planner satisfy the filter and
  the sort from one index, avoiding a sequential scan plus sort.
* **Partial indexes** (`WHERE status = 'ACTIVE'`) are smaller than full indexes and match the public search,
  which only ever shows active listings; draft, sold and archived rows cost nothing there.
* **GIN on the generated `tsvector`** turns full-text search from a scan of every row into an index lookup.
* **GiST on the `geography` column** makes `ST_DWithin` use a bounding-box index search instead of computing a
  distance for each row.
* **Keyset vs offset pagination:** `OFFSET n` must walk and discard `n` rows, so the cost grows with the page
  number and an index barely helps (compare the two pagination rows); a keyset condition seeks straight to the page. Both are supported by the API (`cursor=` parameter);
  the web UI itself uses numbered pages (offset), which is fine for the first pages of a filtered result set.
* **Trade-off:** every index costs disk (above) and slows writes slightly. The set is deliberately small and
  each index maps to a query the application actually issues.

## Reproduce an individual plan

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, title, price FROM properties
WHERE status = 'ACTIVE' AND locality_id = '<uuid>' AND price BETWEEN 5000000 AND 20000000
ORDER BY price, id LIMIT 20;
```

The service also logs any statement slower than `SLOW_QUERY_MS` (default 200 ms) as a structured
`slow query` warning, and every service exposes request-latency histograms on `/metrics`.

## Cache effect

Search and detail responses are cached in Redis (cache-aside, versioned keys, 60 s / 300 s TTL), so repeated
identical searches skip PostgreSQL entirely. Hit/miss counters are exposed on `/metrics`
(`cache_requests_total{namespace, result="hit|miss"}`).
