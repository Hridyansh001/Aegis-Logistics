from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import OrmBase, SessionLocal, engine, get_db
from app.models import Corridor, MilitaryBase,SupplyItem,InventoryBatch
from app.schemas import CorridorOut, TheaterTopologyOut, ThreatUpdateIn,InventoryBatchOut,SupplyItemOut,AllocatedBatchDetails,StockReservationIn,StockReservationOut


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


@asynccontextmanager
async def lifespan(app: FastAPI):
    OrmBase.metadata.create_all(bind=engine)
    seed_theater_if_empty()
    yield


app = FastAPI(title="Aegis Logistics Engine", version="0.1.0", lifespan=lifespan)


@app.get("/api/v1/theater/topology", response_model=TheaterTopologyOut)
def get_theater_topology(db: Session = Depends(get_db)):
    bases = db.scalars(select(MilitaryBase)).all()
    corridors = db.scalars(select(Corridor)).all()
    return TheaterTopologyOut(bases=bases, corridors=corridors)


@app.post("/api/v1/intel/corridors/{corridor_id}/strike", response_model=CorridorOut)
def simulate_corridor_strike(corridor_id: int, db: Session = Depends(get_db)):
    corridor = db.get(Corridor, corridor_id)
    if not corridor:
        raise HTTPException(status_code=404, detail="Corridor not found")

    corridor.status = "COMPROMISED"
    corridor.threat_score = 1.0
    db.commit()
    db.refresh(corridor)
    return corridor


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