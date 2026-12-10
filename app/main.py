from contextlib import asynccontextmanager
import math
from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pgvector.psycopg import register_vector
from sqlalchemy import event, select,text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import OrmBase, SessionLocal, engine, get_db
from app.embeddings import embed_text
from app.models import (
    ConvoyMission,
    Corridor,
    DoctrineChunk,
    InventoryBatch,
    MilitaryBase,
    SupplyItem,
)
from app.routing import find_tactical_route
from app.schemas import (
    AdvisorQueryIn,
    AdvisorResponseOut,
    AllocatedBatchDetails,
    ConvoyDispatchin,
    ConvoyMissionOut,
    CorridorOut,
    DoctrineChunkIn,
    DoctrineChunkOut,
    InventoryBatchOut,
    MatchedDoctrineOut,
    StockReservationIn,
    StockReservationOut,
    StrikeWithRerouteOut,
    SupplyItemOut,
    TheaterTopologyOut,
    ThreatUpdateIn,
)


@event.listens_for(engine, "connect")
def _register_pgvector(dbapi_connection, connection_record):
    dbapi_connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
    dbapi_connection.commit()
    register_vector(dbapi_connection)


def seed_theater_if_empty():
    with SessionLocal() as db:
        existing = db.scalar(select(MilitaryBase).limit(1))
        if existing:
            return

        depot = MilitaryBase(
            code="DEPOT-NORTH", name="Northern Strategic Depot",
            echelon_type="STRATEGIC_DEPOT", latitude=34.15, longitude=77.58
        )
        db.add(depot)
        db.flush()

        staging = MilitaryBase(
            code="STAGE-BRAVO", name="Bravo Forward Staging Base",
            echelon_type="STAGING_BASE", parent_base_id=depot.base_id,
            latitude=34.35, longitude=77.82
        )
        db.add(staging)
        db.flush()

        fob_alpha = MilitaryBase(
            code="FOB-ALPHA", name="FOB Alpha (Highland Sector)",
            echelon_type="FOB", parent_base_id=staging.base_id,
            latitude=34.58, longitude=78.10
        )
        db.add(fob_alpha)
        db.flush()

        corridors = [
            Corridor(code="MSR-IRON", from_base_id=depot.base_id, to_base_id=staging.base_id, distance_km=48.0, max_tonnage=60.0, threat_score=0.1),
            Corridor(code="MSR-VIPER", from_base_id=staging.base_id, to_base_id=fob_alpha.base_id, distance_km=36.0, max_tonnage=40.0, threat_score=0.2),
            Corridor(code="ASR-RIDGE", from_base_id=depot.base_id, to_base_id=fob_alpha.base_id, distance_km=92.0, max_tonnage=25.0, threat_score=0.4),
        ]
        db.add_all(corridors)
        db.commit()


def seed_inventory_if_empty():
    with SessionLocal() as db:
        existing_item = db.scalar(select(SupplyItem).limit(1))
        if existing_item:
            return
        depot = db.scalar(select(MilitaryBase).where(MilitaryBase.code == "DEPOT-NORTH"))
        staging = db.scalar(select(MilitaryBase).where(MilitaryBase.code == "STAGE-BRAVO"))
        if not depot or not staging:
            return
        medkit = SupplyItem(sku="MED-TRAUMA", name="COMBAT TRAUMA MED KIT", category="MEDICAL", unit_weight_kg=4.0)
        ammo_crate = SupplyItem(sku="AMMO CRATE", name="5.5 CALIBER AMMO", category="AMMUNITION", unit_weight_kg=6.0)
        fuel_drum = SupplyItem(sku="FUEL", name="FUEL DRUM", category="FUEL SUPPLY", unit_weight_kg=5.0)
        db.add_all([medkit, ammo_crate, fuel_drum])
        db.flush()

        batches = [
            InventoryBatch(base_id=depot.base_id, item_id=medkit.item_id, lot_number="LOT-01", quantity_available=40, priority_rank=1),
            InventoryBatch(base_id=depot.base_id, item_id=medkit.item_id, lot_number="LOT-02", quantity_available=60, priority_rank=1),
            InventoryBatch(base_id=depot.base_id, item_id=ammo_crate.item_id, lot_number="LOT-03", quantity_available=40, priority_rank=2),
            InventoryBatch(base_id=depot.base_id, item_id=fuel_drum.item_id, lot_number="LOT-04", quantity_available=30, priority_rank=1),
            InventoryBatch(base_id=staging.base_id, item_id=medkit.item_id, lot_number="LOT-05", quantity_available=50, priority_rank=1),
            InventoryBatch(base_id=staging.base_id, item_id=ammo_crate.item_id, lot_number="LOT-06", quantity_available=60, priority_rank=56),
        ]
        db.add_all(batches)
        db.commit()


def seed_doctrine_if_empty():
    with SessionLocal() as db:
        existing = db.scalar(select(DoctrineChunk).limit(1))
        if existing:
            return

        entries = [
            (
                "SOP-ROUTE-01",
                "contested corridor threshhold",
                "corridors at threat 0.5 or higher shift to contested",
            ),
            (
                "SOP-ROUTE-02",
                "ridge bypass tonnage ceiling",
                "asr-ridge caps loads at 25 tonnes",
            ),
            (
                "SOP-STOCK-03",
                "FEFO Medical Rotation",
                "Reserve lowest priority_rank trauma lots first. Abort and release stock if no open corridor clears cargo weight.",
            ),
            (
                "SOP-STRIKE-04",
                "blocked convoy hold",
                "when a strike leaves a convoy blocked with 0 valid paths hold at the last secure base",
            ),
        ]

        chunks = [
            DoctrineChunk(
                code=code,
                title=title,
                content=content,
                embedding=embed_text(f"{title} {content}"),
            )
            for code, title, content in entries
        ]
        db.add_all(chunks)
        db.commit()


def _reserve_stock_in_tx(
    db: Session,
    base: MilitaryBase,
    item: SupplyItem,
    quantity: int,
) -> tuple[float, list[AllocatedBatchDetails]]:
    stmt = (
        select(InventoryBatch)
        .where(
            InventoryBatch.base_id == base.base_id,
            InventoryBatch.item_id == item.item_id,
            InventoryBatch.quantity_available > 0,
        )
        .order_by(InventoryBatch.priority_rank.asc(), InventoryBatch.batch_id.asc())
        .with_for_update(skip_locked=True)
    )
    locked_batches = db.scalars(stmt).all()

    remaining_need = quantity
    allocations: list[AllocatedBatchDetails] = []

    for batch in locked_batches:
        if remaining_need == 0:
            break
        take = min(batch.quantity_available, remaining_need)
        batch.quantity_available -= take
        batch.quantity_reserved += take
        remaining_need -= take

        allocations.append(
            AllocatedBatchDetails(
                batch_id=batch.batch_id,
                lot_number=batch.lot_number,
                reserved_now=take,
                remaining_available=batch.quantity_available,
            )
        )

    if remaining_need > 0:
        db.rollback()
        raise HTTPException(status_code=409, detail="stuff not available as per need")

    total_weight_tonnes = round((quantity * item.unit_weight_kg) / 1000.0, 4)
    return total_weight_tonnes, allocations


@asynccontextmanager
async def lifespan(app: FastAPI):
    OrmBase.metadata.create_all(bind=engine)
    seed_theater_if_empty()
    seed_inventory_if_empty()
    seed_doctrine_if_empty()
    yield


app = FastAPI(title="Aegis Logistics Engine", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins = [
        "http://127.0.0.1:5500",
        "http://localhost:5500",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def health_check():
    return {
        "service": "Aegis Logistics Engine",
        "status": "ONLINE",
        "docs_url": "/docs",
        "topology_url": "/api/v1/theater/topology",
    }


@app.get("/api/v1/theater/topology", response_model=TheaterTopologyOut)
def get_theater_topology(db: Session = Depends(get_db)):
    bases = db.scalars(select(MilitaryBase)).all()
    corridors = db.scalars(select(Corridor)).all()
    return TheaterTopologyOut(bases=bases, corridors=corridors)

@app.post("/api/v1/theater/reset")
def reset_theater(db: Session = Depends(get_db)):
    db.execute(
        text(
            "TRUNCATE TABLE convoy_missions, inventory_batches, corridors, bases, supply_items, doctrine_chunks "
            "RESTART IDENTITY CASCADE;"
        )
    )
    db.commit()

    seed_theater_if_empty()
    seed_inventory_if_empty()
    seed_doctrine_if_empty()

    return {"status": "RESET_COMPLETE"}
    
@app.post("/api/v1/intel/corridors/{corridor_id}/strike", response_model=StrikeWithRerouteOut)
def simulate_corridor_strike(corridor_id: int, db: Session = Depends(get_db)):
    corridor = db.get(Corridor, corridor_id)
    if not corridor:
        raise HTTPException(status_code=404, detail="Corridor not found")

    corridor.status = "COMPROMISED"
    corridor.threat_score = 1.0

    all_corridors = db.scalars(select(Corridor)).all()
    active_missions = db.scalars(
        select(ConvoyMission).where(ConvoyMission.status.in_(["DISPATCHED", "REROUTED"]))
    ).all()

    affected: list[ConvoyMission] = []
    for mission in active_missions:
        if corridor_id not in mission.route_corridor_ids:
            continue

        new_route = find_tactical_route(
            corridors=all_corridors,
            start_base_id=mission.origin_base_id,
            goal_base_id=mission.destination_base_id,
            required_tonnes=mission.cargo_tonnes,
            threat_weight=mission.threat_weight,
        )
        if new_route is None:
            mission.route_corridor_ids = []
            mission.route_corridor_codes = []
            mission.total_distance_km = 0.0
            mission.weighted_cost = 0.0
            mission.status = "BLOCKED"
        else:
            mission.route_corridor_ids = new_route.corridor_ids
            mission.route_corridor_codes = new_route.corridor_codes
            mission.total_distance_km = new_route.total_distance_km
            mission.weighted_cost = new_route.total_weighted_cost
            mission.status = "REROUTED"

        affected.append(mission)

    db.commit()
    db.refresh(corridor)
    for mission in affected:
        db.refresh(mission)

    return StrikeWithRerouteOut(corridor=corridor, affected_missions=affected)


@app.patch("/api/v1/intel/corridors/{corridor_id}/threat", response_model=CorridorOut)
def update_corridor_threat(corridor_id: int, payload: ThreatUpdateIn, db: Session = Depends(get_db)):
    corridor = db.get(Corridor, corridor_id)
    if not corridor:
        raise HTTPException(status_code=404, detail="Corridor not found")

    corridor.threat_score = payload.threat_score
    if corridor.status != "COMPROMISED":
        corridor.status = "CONTESTED" if payload.threat_score >= 0.5 else "OPEN"
    db.commit()
    db.refresh(corridor)
    return corridor


@app.get("/api/v1/inventory/items", response_model=list[SupplyItemOut])
def list_supply_items(db: Session = Depends(get_db)):
    return db.scalars(select(SupplyItem).order_by(SupplyItem.item_id)).all()


@app.get("/api/v1/inventory/bases/{base_id}", response_model=list[InventoryBatchOut])
def get_base_inventory(base_id: int, db: Session = Depends(get_db)):
    base = db.get(MilitaryBase, base_id)
    if not base:
        raise HTTPException(status_code=404, detail="inventory not found")

    stmt = (
        select(InventoryBatch)
        .where(InventoryBatch.base_id == base_id)
        .order_by(InventoryBatch.item_id, InventoryBatch.priority_rank, InventoryBatch.batch_id)
    )
    return db.scalars(stmt).all()


@app.post("/api/v1/inventory/reserve", response_model=StockReservationOut)
def reserve_stock(payload: StockReservationIn, db: Session = Depends(get_db)):
    base = db.get(MilitaryBase, payload.base_id)
    if not base:
        raise HTTPException(status_code=404, detail="base is not available")
    item = db.scalar(select(SupplyItem).where(SupplyItem.sku == payload.item_sku))
    if not item:
        raise HTTPException(status_code=404, detail="item not available")

    total_weight_tonnes, allocations = _reserve_stock_in_tx(db, base, item, payload.quantity)
    db.commit()

    return StockReservationOut(
        base_id=payload.base_id,
        item_sku=payload.item_sku,
        total_reserved=payload.quantity,
        total_weight_tonnes=total_weight_tonnes,
        allocations=allocations,
    )


@app.get("/api/v1/convoys", response_model=list[ConvoyMissionOut])
def list_convoys(db: Session = Depends(get_db)):
    return db.scalars(select(ConvoyMission).order_by(ConvoyMission.mission_id)).all()


@app.post("/api/v1/convoys/dispatch", response_model=ConvoyMissionOut)
def dispatch_convoy(payload: ConvoyDispatchin, db: Session = Depends(get_db)):
    origin = db.get(MilitaryBase, payload.origin_base_id)
    destination = db.get(MilitaryBase, payload.destination_base_id)
    if not origin or not destination:
        raise HTTPException(status_code=404, detail="Origin or destination base not found")

    item = db.scalar(select(SupplyItem).where(SupplyItem.sku == payload.item_sku))
    if not item:
        raise HTTPException(status_code=404, detail=f"Supply SKU '{payload.item_sku}' not found")

    cargo_tonnes, _ = _reserve_stock_in_tx(db, origin, item, payload.quantity)

    corridors = db.scalars(select(Corridor)).all()
    route = find_tactical_route(
        corridors=corridors,
        start_base_id=origin.base_id,
        goal_base_id=destination.base_id,
        required_tonnes=cargo_tonnes,
        threat_weight=payload.threat_weight,
    )
    if route is None:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"No open route from {origin.code} to {destination.code} supports {cargo_tonnes} tonnes.",
        )

    mission = ConvoyMission(
        callsign=payload.callsign,
        origin_base_id=origin.base_id,
        destination_base_id=destination.base_id,
        item_id=item.item_id,
        quantity=payload.quantity,
        cargo_tonnes=cargo_tonnes,
        threat_weight=payload.threat_weight,
        route_corridor_ids=route.corridor_ids,
        route_corridor_codes=route.corridor_codes,
        total_distance_km=route.total_distance_km,
        weighted_cost=route.total_weighted_cost,
        status="DISPATCHED",
    )
    db.add(mission)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Callsign '{payload.callsign}' already exists.")

    db.refresh(mission)
    return mission


@app.get("/api/v1/advisor/doctrine", response_model=list[DoctrineChunkOut])
def list_doctrine(db: Session = Depends(get_db)):
    return db.scalars(select(DoctrineChunk).order_by(DoctrineChunk.chunk_id)).all()


@app.post("/api/v1/advisor/doctrine", response_model=DoctrineChunkOut)
def add_doctrine(payload: DoctrineChunkIn, db: Session = Depends(get_db)):
    try:
        vec = embed_text(f"{payload.title} {payload.content}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    chunk = DoctrineChunk(
        code=payload.code,
        title=payload.title,
        content=payload.content,
        embedding=vec,
    )
    db.add(chunk)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Doctrine code '{payload.code}' already exists.")

    db.refresh(chunk)
    return chunk


@app.post("/api/v1/advisor/ask", response_model=AdvisorResponseOut)
def ask_advisor(payload: AdvisorQueryIn, db: Session = Depends(get_db)):
    try:
        query_vec = embed_text(payload.question)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    distance_col = DoctrineChunk.embedding.cosine_distance(query_vec).label("distance")
    stmt = select(DoctrineChunk, distance_col).order_by(distance_col.asc()).limit(payload.top_k)
    rows = db.execute(stmt).all()

    retrieved: list[MatchedDoctrineOut] = []
    for chunk, distance in rows:
        dist = float(distance)
        sim = 0.0 if math.isnan(dist) else round(1.0 - dist, 4)
        retrieved.append(
            MatchedDoctrineOut(
                code=chunk.code,
                title=chunk.title,
                content=chunk.content,
                similarity=sim,
            )
        )

    corridors = db.scalars(select(Corridor).order_by(Corridor.corridor_id)).all()
    missions = db.scalars(select(ConvoyMission).order_by(ConvoyMission.mission_id)).all()

    corridor_alerts = [
        f"{c.code} is {c.status} (threat={c.threat_score}, max={c.max_tonnage}t)"
        for c in corridors
        if c.status != "OPEN"
    ]
    convoy_alerts = [
        f"{m.callsign} is {m.status} ({m.cargo_tonnes}t, route={m.route_corridor_codes or 'NONE'})"
        for m in missions
        if m.status in ("REROUTED", "BLOCKED")
    ]

    lead = retrieved[0] if retrieved else None
    parts = [f"Apply {lead.code} ({lead.title}): {lead.content}"] if lead else []
    if corridor_alerts:
        parts.append("Live corridors: " + "; ".join(corridor_alerts) + ".")
    else:
        parts.append("All corridors are currently OPEN.")
    if convoy_alerts:
        parts.append("Attention convoys: " + "; ".join(convoy_alerts) + ".")

    return AdvisorResponseOut(
        question=payload.question,
        retrieved_doctrine=retrieved,
        live_corridor_alerts=corridor_alerts,
        live_convoy_alerts=convoy_alerts,
        recommendation=" ".join(parts),
    )