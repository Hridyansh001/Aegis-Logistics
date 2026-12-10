# Aegis Logistics

Full-stack tactical logistics simulation engine built with **FastAPI**, **PostgreSQL 18 (`pgvector`)**, and **Leaflet**. The platform models multi-echelon supply distribution across the Ladakh sector (`DEPOT-NORTH` → `STAGE-BRAVO` → `FOB-ALPHA`), pairing row-level inventory concurrency control with threat-weighted graph routing, live strike replanning, and hybrid doctrine retrieval.

---

## Core Engineering Highlights

* **Threat-Weighted Dijkstra Routing (`app/routing.py`)**
  Computes optimal paths across a directed corridor graph using the risk-adjusted edge cost `cost = distance_km × (1 + threat_weight × threat_score)`. Corridors marked `COMPROMISED` or below the cargo's tonnage (`max_tonnage < required_tonnes`) are filtered out prior to traversal. Adjusting `threat_weight` dynamically shifts routing decisions between shorter main supply routes (`MSR-IRON` + `MSR-VIPER`, 84 km) and higher-distance, weight-capped bypasses (`ASR-RIDGE`, 92 km, 25t ceiling).

* **FEFO Inventory Allocation & Row-Level Concurrency (`FOR UPDATE SKIP LOCKED`)**
  Reserves cargo across multi-lot batches ordered by `priority_rank` (First-Expired, First-Out) and `batch_id`. PostgreSQL row-level locking prevents double-booking under concurrent dispatch requests.

* **Atomic Dispatch & Rollback Guarantees**
  Inventory reservation and route validation execute within a single database transaction. If stock is insufficient, a callsign collides, or no open corridor supports the payload's weight, `db.rollback()` releases all held inventory batches cleanly.

* **Strike-Triggered Live Replanning**
  Simulating a strike (`POST /api/v1/intel/corridors/{corridor_id}/strike`) marks the target corridor `COMPROMISED` (`threat_score = 1.0`), queries all active `DISPATCHED` and `REROUTED` missions traversing that edge, and automatically recalculates surviving routes—updating missions to `REROUTED` or flagging them `BLOCKED` if no valid path remains.

* **Hybrid `pgvector` RAG Doctrine Advisor (`app/embeddings.py`)**
  Encodes Standard Operating Procedures (SOPs) into deterministic 64-dimensional unit vectors via signed `blake2b` token and bigram feature hashing, stores them in PostgreSQL `VECTOR(64)` columns, and ranks matches using cosine distance (`<=>`) merged with live `CONTESTED`/`COMPROMISED` corridor and `REROUTED`/`BLOCKED` convoy telemetry.

* **Interactive Leaflet Command UI (`frontend/`)**
  Synchronizes normalized REST responses (`bases`, `corridors`, `convoys`, and per-base FEFO lots) into client-side `Map` indexes, supporting direct map-click inspection, live threat sliders, strike simulation, and one-click theater resets.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.13, FastAPI, Uvicorn, Pydantic v2 |
| **Database & ORM** | PostgreSQL 18, SQLAlchemy 2.0, `psycopg`, `pgvector` |
| **Routing & Vector Search** | Custom Priority-Queue Dijkstra (`heapq`), Cosine Similarity (`<=>`) |
| **Frontend** | Vanilla HTML5, CSS3, ES6+ JavaScript, Leaflet `1.9.4`, OpenStreetMap |

---

## Project Structure

```text
Aegis Logistics/
├── run                     # Executable launcher pinning .venv Uvicorn server
├── app/
│   ├── database.py         # SQLAlchemy engine, SessionLocal, and FastAPI DB dependency
│   ├── models.py           # ORM tables: bases, corridors, supply_items, inventory_batches, convoy_missions, doctrine_chunks
│   ├── schemas.py          # Pydantic request/response contracts
│   ├── routing.py          # Threat-weighted, capacity-constrained Dijkstra pathfinder
│   ├── embeddings.py       # Deterministic 64-dim blake2b feature-hashing vectorizer
│   └── main.py             # FastAPI routes, lifespan auto-seeding, CORS, and transaction orchestration
└── frontend/
    ├── index.html          # Split-pane tactical map and tabbed inspector layout
    ├── styles.css          # Dark-mode command UI and inverted OSM tile filter
    └── app.js              # Leaflet rendering, state synchronization, and REST client
```

---

## Local Setup & Quickstart

### 1. Prerequisites
* **Python 3.11+**
* **PostgreSQL 18** with the **`pgvector`** extension installed
* **VS Code** with the **Live Server** extension (or any local static HTTP server on port `5500`)

### 2. Create the Database
Create a PostgreSQL database named `aegis_logistics` (the FastAPI lifespan hook automatically enables `CREATE EXTENSION IF NOT EXISTS vector`, creates all tables, and seeds initial theater data on first boot):

```bash
psql -U postgres -c "CREATE DATABASE aegis_logistics;"
```

*(Ensure the connection URL in `app/database.py` matches your local PostgreSQL username, password, and port.)*

### 3. Install Python Dependencies
```bash
python3 -m venv .venv
.venv/bin/python -m pip install fastapi uvicorn sqlalchemy "psycopg[binary]" pgvector pydantic
```

### 4. Start the Backend Server
Make the launcher executable once and start Uvicorn on `http://127.0.0.1:8000`:

```bash
chmod +x run
./run
```

Interactive Swagger API documentation is available at `http://127.0.0.1:8000/docs`.

### 5. Launch the Tactical Frontend
1. Open `frontend/index.html` in VS Code and click **Go Live** (serves on `http://127.0.0.1:5500/frontend/index.html`).
2. Verify the top-left HUD indicator turns green (`API ONLINE :8000`) and displays the three Ladakh bases (`DEPOT-NORTH`, `STAGE-BRAVO`, `FOB-ALPHA`).

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/theater/topology` | Fetch all bases and corridor edges with live status and threat scores |
| `POST` | `/api/v1/theater/reset` | Truncate all tables, reset identity sequences, and re-seed initial theater state |
| `PATCH` | `/api/v1/intel/corridors/{corridor_id}/threat` | Update corridor `threat_score` (`0.0`–`1.0`) and toggle `OPEN` / `CONTESTED` |
| `POST` | `/api/v1/intel/corridors/{corridor_id}/strike` | Mark corridor `COMPROMISED` and automatically reroute or block affected convoys |
| `GET` | `/api/v1/inventory/items` | List catalog supply SKUs and unit weights |
| `GET` | `/api/v1/inventory/bases/{base_id}` | Inspect FEFO inventory lots (`quantity_available`, `quantity_reserved`, `priority_rank`) |
| `POST` | `/api/v1/inventory/reserve` | Atomically lock and split stock across priority lots |
| `GET` | `/api/v1/convoys` | List all dispatched, rerouted, and blocked convoy missions |
| `POST` | `/api/v1/convoys/dispatch` | Reserve cargo and dispatch a convoy along the lowest threat-weighted path |
| `GET` / `POST` | `/api/v1/advisor/doctrine` | List or ingest SOP doctrine chunks into `pgvector` |
| `POST` | `/api/v1/advisor/ask` | Query top-`k` SOP matches via cosine similarity fused with live theater alerts |

---

## Demo Walkthrough

1. **FEFO Splitting & Optimal Dispatch:** In the **Dispatch** tab, send `CONVOY-01` from `DEPOT-NORTH` to `FOB-ALPHA` with `55` units of `MED-TRAUMA` (`threat_weight = 5.0`). Dijkstra selects `MSR-IRON / MSR-VIPER` (84 km), while `DEPOT-NORTH` drains `LOT-01` (40 units) before taking 15 units from `LOT-02`.
2. **Soft Threat Flip:** Click `MSR-IRON` on the map, raise its threat score to `0.85`, and click **Update Threat**. Dispatching `CONVOY-02` (`10` units of `FUEL`, `threat_weight = 5.0`) automatically routes via `ASR-RIDGE` because risk-weighted cost favors the longer bypass.
3. **Hard Strike & Live Reroute:** Select `MSR-IRON` and click **Simulate Strike**. `MSR-IRON` turns dashed red (`COMPROMISED`), and `CONVOY-01` automatically flips from `DISPATCHED` to `REROUTED` onto `ASR-RIDGE`.
4. **Rollback & Network Cut Guardrails:** Attempting to dispatch `999` units of `FUEL` returns HTTP `409` without altering lot counts. Striking `ASR-RIDGE` cuts the final path and transitions active convoys to `BLOCKED`.
5. **Hybrid RAG Query:** Open **RAG Advisor** and query *"What happens when a convoy is blocked with zero paths?"* to retrieve `SOP-STRIKE-04` paired with live `COMPROMISED` corridor and `BLOCKED` convoy alerts.
6. **Clean Reset:** Click **Reset Theater** in the top HUD bar to restore all corridors, inventory lots, and missions to baseline.
