#!/usr/bin/env python3
"""Measure the effect of the PostgreSQL indexes on realistic EstateIQ queries.

What it does
  1. Creates a scratch database (estateiq_perf), applies the real Alembic migrations of the property service
     and loads N synthetic listings with generate_series().
  2. Drops every secondary index declared in services/property/app/db_indexes.py and runs each query
     with EXPLAIN (ANALYZE, BUFFERS): this is the "before" measurement.
  3. Re-creates the indexes (the exact DDL the migration ships), ANALYZEs, and repeats: the "after" measurement.
  4. Writes docs/PERFORMANCE.md and scripts/perf_results.json from what was measured. Nothing is hand-typed.

Usage:  python scripts/perf_benchmark.py [--rows 200000] [--runs 7]
Needs a PostgreSQL 16 server with PostGIS. Connection: PERF_ADMIN_URL (default postgresql://estateiq:estateiq@localhost:5432/postgres)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg

ROOT = Path(__file__).resolve().parent.parent
PROPERTY_SERVICE = ROOT / "services" / "property"
sys.path.insert(0, str(PROPERTY_SERVICE))
from app.db_indexes import PROPERTY_INDEXES  # noqa: E402

# Created by the migration outside db_indexes.py (plain index on created_at); treated as part of the index set
# so the "before" run really has no secondary index on `properties`.
EXTRA_INDEXES = [("ix_properties_created", "CREATE INDEX ix_properties_created ON properties (created_at)")]
ALL_INDEXES = PROPERTY_INDEXES + EXTRA_INDEXES

ADMIN_URL = os.environ.get("PERF_ADMIN_URL", "postgresql://estateiq:estateiq@localhost:5432/postgres")
PERF_DB = "estateiq_perf"

CENTER_LAT, CENTER_LON = 28.4595, 77.0266  # Gurugram

WORDS = (
    "spacious bright modern renovated quiet airy corner gated secure sunny premium elegant compact "
    "family balcony kitchen parking garden terrace lift metro market school hospital park clubhouse "
    "wardrobe flooring marble tiles ventilated vastu facing road connectivity society tower block "
    "floor view lawn lobby power backup water supply maintenance visitor"
).split()
RARE = ["swimming pool", "private elevator", "rooftop lounge", "home theatre", "heated flooring", "wine cellar"]


def with_db(url: str, db: str) -> str:
    parts = urlparse(url)
    return urlunparse(parts._replace(path=f"/{db}"))


def setup(rows: int) -> str:
    perf_url = with_db(ADMIN_URL, PERF_DB)
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {PERF_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {PERF_DB}")
    sa_url = perf_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    env = {**os.environ, "DATABASE_URL": sa_url, "JWT_SECRET": "benchmark-only-secret-value"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=PROPERTY_SERVICE, env=env, check=True)

    words_sql = "ARRAY[" + ",".join(f"'{w}'" for w in WORDS) + "]"
    rare_sql = "ARRAY[" + ",".join(f"'{w}'" for w in RARE) + "]"
    with psycopg.connect(perf_url, autocommit=True) as conn:
        conn.execute(
            """INSERT INTO localities (id, name, slug, city, state, latitude, longitude)
               SELECT gen_random_uuid(), 'Locality ' || g, 'locality-' || g, 'Gurugram', 'Haryana',
                      %s + (random() - 0.5) * 0.4, %s + (random() - 0.5) * 0.4
               FROM generate_series(1, 40) g""",
            (CENTER_LAT, CENTER_LON),
        )
        # Indexes are dropped first so the bulk load is not slowed down by them; they are rebuilt later.
        for name, _ in ALL_INDEXES:
            conn.execute(f"DROP INDEX IF EXISTS {name}")
        conn.execute(
            f"""INSERT INTO properties (id, title, description, property_type, listing_type, price, area_sqft,
                    bedrooms, bathrooms, furnishing_status, locality_id, address, latitude, longitude, status,
                    agent_id, agent_name, is_demo, created_at, updated_at)
               SELECT gen_random_uuid(),
                      'Benchmark home ' || g,
                      array_to_string(ARRAY(SELECT ({words_sql})[1 + floor(random() * {len(WORDS)})::int]
                                            FROM generate_series(1, 18)), ' ')
                        || CASE WHEN random() < 0.01 THEN ' ' || ({rare_sql})[1 + floor(random() * {len(RARE)})::int]
                                ELSE '' END,
                      (ARRAY['APARTMENT','VILLA','INDEPENDENT_HOUSE','BUILDER_FLOOR','PLOT','STUDIO'])[1 + floor(random()*6)::int],
                      CASE WHEN random() < 0.7 THEN 'SALE' ELSE 'RENT' END,
                      round((2000000 + random() * random() * 120000000)::numeric, 2),
                      500 + floor(random() * 4500)::int,
                      floor(random() * 6)::int, 1 + floor(random() * 4)::int,
                      'UNFURNISHED', l.id, 'Benchmark address ' || g,
                      l.latitude + (random() - 0.5) * 0.04, l.longitude + (random() - 0.5) * 0.04,
                      CASE WHEN random() < 0.62 THEN 'ACTIVE'
                           WHEN random() < 0.3 THEN 'DRAFT' WHEN random() < 0.5 THEN 'SOLD' ELSE 'ARCHIVED' END,
                      uuid_in(md5('agent' || (g %% 25))::cstring), 'Agent ' || (g %% 25), true,
                      now() - random() * interval '730 days', now()
               FROM generate_series(1, %s) g
               JOIN LATERAL (SELECT * FROM localities ORDER BY id OFFSET (g %% 40) LIMIT 1) l ON true""",
            (rows,),
        )
        conn.execute("ANALYZE")
    return perf_url


def pick_parameters(conn: psycopg.Connection) -> dict:
    locality = conn.execute(
        "SELECT locality_id FROM properties WHERE status='ACTIVE' GROUP BY 1 ORDER BY 1 LIMIT 1 OFFSET 7"
    ).fetchone()[0]
    agent = conn.execute("SELECT agent_id FROM properties LIMIT 1").fetchone()[0]
    lat, lon = conn.execute("SELECT latitude, longitude FROM localities ORDER BY id LIMIT 1 OFFSET 3").fetchone()
    cursor_row = conn.execute(
        "SELECT price, id FROM properties WHERE status='ACTIVE' ORDER BY price, id OFFSET 100000 LIMIT 1"
    ).fetchone()
    return {
        "locality": locality,
        "agent": agent,
        "lat": lat,
        "lon": lon,
        "cursor_price": cursor_row[0],
        "cursor_id": cursor_row[1],
    }


def queries(p: dict) -> list[dict]:
    """The statements mirror what services/property/app/repository.py issues."""
    return [
        {
            "key": "locality_price",
            "title": "Filter by locality and price range, cheapest first",
            "sql": "SELECT id, title, price FROM properties WHERE status='ACTIVE' AND locality_id=%(locality)s "
            "AND price BETWEEN 5000000 AND 20000000 ORDER BY price, id LIMIT 20",
        },
        {
            "key": "bedrooms_price",
            "title": "3-bedroom sale listings under 2 crore",
            "sql": "SELECT id, title, price FROM properties WHERE status='ACTIVE' AND listing_type='SALE' "
            "AND bedrooms=3 AND price <= 20000000 ORDER BY price, id LIMIT 20",
        },
        {
            "key": "newest",
            "title": "Newest active listings (default sort)",
            "sql": "SELECT id, title FROM properties WHERE status='ACTIVE' ORDER BY created_at DESC, id DESC LIMIT 20",
        },
        {
            "key": "fulltext",
            "title": "Full-text search: “swimming pool”",
            "sql": "SELECT id, title, ts_rank_cd(search_vector, q) AS rank FROM properties, "
            "websearch_to_tsquery('english', 'swimming pool') q WHERE search_vector @@ q AND status='ACTIVE' "
            "ORDER BY rank DESC, id DESC LIMIT 20",
        },
        {
            "key": "nearby",
            "title": "Homes within 2 km of a point, nearest first (PostGIS)",
            "sql": "SELECT id, title, ST_Distance(location, pt) AS d FROM properties, "
            "(SELECT ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)::geography AS pt) x "
            "WHERE status='ACTIVE' AND ST_DWithin(location, pt, 2000) ORDER BY d LIMIT 20",
        },
        {
            "key": "agent",
            "title": "An agent's active listings (agent console)",
            "sql": "SELECT id, title FROM properties WHERE agent_id=%(agent)s AND status='ACTIVE' LIMIT 50",
        },
        {
            "key": "offset_deep",
            "title": "Page 5,001 of price-sorted results using OFFSET",
            "sql": "SELECT id, title, price FROM properties WHERE status='ACTIVE' ORDER BY price, id "
            "OFFSET 100000 LIMIT 20",
        },
        {
            "key": "keyset_deep",
            "title": "The same page using a keyset (cursor) condition",
            "sql": "SELECT id, title, price FROM properties WHERE status='ACTIVE' "
            "AND (price, id) > (%(cursor_price)s, %(cursor_id)s) ORDER BY price, id LIMIT 20",
        },
    ]


def plan_nodes(node: dict, acc: list[str]) -> list[str]:
    label = node["Node Type"] + (f" on {node['Index Name']}" if "Index Name" in node else "")
    acc.append(label)
    for child in node.get("Plans", []):
        plan_nodes(child, acc)
    return acc


def measure(conn: psycopg.Connection, q: dict, params: dict, runs: int) -> dict:
    sql = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + q["sql"]
    conn.execute(sql, params).fetchone()  # warm-up (fills caches, not counted)
    times, plan = [], None
    for _ in range(runs):
        doc = conn.execute(sql, params).fetchone()[0][0]
        times.append(doc["Execution Time"])
        plan = doc
    nodes = plan_nodes(plan["Plan"], [])
    scan_nodes = [n for n in nodes if "Scan" in n]
    buffers = plan["Plan"].get("Shared Hit Blocks", 0) + plan["Plan"].get("Shared Read Blocks", 0)
    return {
        "median_ms": round(statistics.median(times), 3),
        "min_ms": round(min(times), 3),
        "plan": scan_nodes,
        "buffers": buffers,
    }


def run_phase(url: str, params: dict, runs: int) -> dict:
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("SET jit = off")
        return {q["key"]: measure(conn, q, params, runs) for q in queries(params)}


def table_size(url: str) -> dict:
    with psycopg.connect(url, autocommit=True) as conn:
        heap = conn.execute("SELECT pg_total_relation_size('properties') - pg_indexes_size('properties')").fetchone()[0]
        idx = {
            name: conn.execute("SELECT pg_relation_size(%s::regclass)", (name,)).fetchone()[0]
            for name, _ in ALL_INDEXES
        }
        version = conn.execute("SHOW server_version").fetchone()[0]
        postgis = conn.execute("SELECT postgis_lib_version()").fetchone()[0]
        rows = conn.execute("SELECT count(*) FROM properties").fetchone()[0]
        active = conn.execute("SELECT count(*) FROM properties WHERE status='ACTIVE'").fetchone()[0]
    return {"heap": heap, "indexes": idx, "pg": version, "postgis": postgis, "rows": rows, "active": active}


def mb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB"


def fmt_ms(v: float) -> str:
    return f"{v:,.2f} ms" if v < 100 else f"{v:,.0f} ms"


def render(data: dict) -> str:
    before, after, meta = data["before"], data["after"], data["meta"]
    qs = {q["key"]: q for q in queries({"cursor_price": 0, "cursor_id": 0})}
    rows = []
    for key, q in qs.items():
        b, a = before[key], after[key]
        speed = b["median_ms"] / a["median_ms"] if a["median_ms"] else float("inf")
        rows.append(
            f"| {q['title']} | {fmt_ms(b['median_ms'])} | {fmt_ms(a['median_ms'])} | **{speed:,.1f}×** | "
            f"{', '.join(sorted({n.split(' on ')[0] for n in b['plan']})) or '—'} | "
            f"{', '.join(a['plan']) or '—'} |"
        )
    sizes = "\n".join(f"| `{n}` | {mb(s)} |" for n, s in meta["indexes"].items())
    ddl = "\n".join(f"{sql};" for _, sql in ALL_INDEXES)
    return f"""# Performance

All numbers on this page were produced by [`scripts/perf_benchmark.py`](../scripts/perf_benchmark.py) and
copied from its output; none are estimated. Re-run it to reproduce them on your own machine
(`python scripts/perf_benchmark.py --rows {meta["rows"]}`).

## Method

* **Dataset:** {meta["rows"]:,} synthetic listings ({meta["active"]:,} `ACTIVE`) across 40 localities around Gurugram,
  generated with `generate_series()`. Prices are skewed towards the low end, a small share of descriptions
  contain rare phrases, and coordinates are scattered within a few km of each locality. It is *synthetic data*:
  absolute timings on your data will differ, the relative effect of the indexes is what matters here.
* **Schema:** the real Alembic migration of the property service, so the table, generated columns and
  index DDL are identical to what ships.
* **Before:** every secondary index on `properties` dropped (primary key only), `ANALYZE` run.
* **After:** the indexes in `services/property/app/db_indexes.py` (plus the plain `created_at` index from the
  migration) created, `ANALYZE` run.
* **Measurement:** `EXPLAIN (ANALYZE, BUFFERS)` execution time (server side, excludes network), one discarded
  warm-up run, then the **median of {meta["runs"]} runs**. JIT disabled. Data is fully cached after warm-up,
  so the gap on a cold cache would be larger, not smaller.
* **Environment:** PostgreSQL {meta["pg"]}, PostGIS {meta["postgis"]}, {meta["cpus"]} vCPU, {meta["os"]}, measured on {meta["date"]}.
  This is a shared sandbox container, not tuned hardware: treat timings as indicative.

## Results

| Query | Without indexes | With indexes | Speed-up | Plan before | Plan after |
|---|---:|---:|---:|---|---|
{chr(10).join(rows)}

## Index set

```sql
{ddl}
```

Size of the table heap: {mb(meta["heap"])}.

| Index | Size |
|---|---:|
{sizes}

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
(`cache_requests_total{{namespace, result="hit|miss"}}`).
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=200_000)
    ap.add_argument("--runs", type=int, default=7)
    args = ap.parse_args()

    print(f"loading {args.rows:,} rows into {PERF_DB} …", flush=True)
    url = setup(args.rows)
    with psycopg.connect(url, autocommit=True) as conn:
        params = pick_parameters(conn)

    print("measuring WITHOUT indexes …", flush=True)
    before = run_phase(url, params, args.runs)

    print("creating indexes …", flush=True)
    with psycopg.connect(url, autocommit=True) as conn:
        for name, sql in ALL_INDEXES:
            conn.execute(f"DROP INDEX IF EXISTS {name}")
            conn.execute(sql)
        conn.execute("ANALYZE properties")

    print("measuring WITH indexes …", flush=True)
    after = run_phase(url, params, args.runs)

    sizes = table_size(url)
    meta = {
        **sizes,
        "runs": args.runs,
        "cpus": os.cpu_count(),
        "os": f"{platform.system()} {platform.release()}",
        "date": date.today().isoformat(),
    }
    data = {"meta": meta, "before": before, "after": after}
    (ROOT / "scripts" / "perf_results.json").write_text(json.dumps(data, indent=2, default=str))
    doc = ROOT / "docs" / "PERFORMANCE.md"
    doc.parent.mkdir(exist_ok=True)
    doc.write_text(render(data))
    for key in before:
        print(f"{key:16s} {before[key]['median_ms']:>10.2f} ms -> {after[key]['median_ms']:>8.2f} ms")
    print(f"wrote {doc}")


if __name__ == "__main__":
    main()
