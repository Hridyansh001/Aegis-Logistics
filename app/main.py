from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException 
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.routing import find_tactical_route
from app.database import OrmBase, SessionLocal, engine, get_db
from app.models import Corridor, MilitaryBase,SupplyItem,InventoryBatch, ConvoyMission
from app.schemas import CorridorOut, TheaterTopologyOut, ThreatUpdateIn,InventoryBatchOut,SupplyItemOut,AllocatedBatchDetails,StockReservationIn,StockReservationOut, ConvoyDispatchin, ConvoyMissionOut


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
        depot = db.scalar(select(MilitaryBase).where(MilitaryBase.code=="DEPOT-NORTH"))
        staging=db.scalar(select(MilitaryBase).where(MilitaryBase.code=="STAGE-BRAVO"))
        if not depot or not staging:
            return 
        medkit = SupplyItem(sku="MED-TRAUMA", name="COMBAT TRAUMA MED KIT",category="MEDICAL",unit_weight_kg=4.0)
        ammo_crate= SupplyItem(sku="AMMO CRATE", name="5.5 CALIBER AMMO", category="AMMUNITION", unit_weight_kg=6.0)
        fuel_drum= SupplyItem(sku="FUEL", name="FUEL DRUM", category="FUEL SUPPLY", unit_weight_kg = 5.0)
        db.add_all([medkit,ammo_crate,fuel_drum])
        db.flush()

        batches=[
            # different lots at depot base north
            InventoryBatch(base_id=depot.base_id, item_id=medkit.item_id, lot_number="LOT-01", quantity_available=40, priority_rank=1),
            InventoryBatch(base_id= depot.base_id, item_id = medkit.item_id, lot_number="LOT-02", quantity_available=60, priority_rank =1),
            InventoryBatch(base_id= depot.base_id, item_id= ammo_crate.item_id, lot_number = "LOT-03", quantity_available= 40, priority_rank = 2),
            InventoryBatch(base_id= depot.base_id, item_id= fuel_drum.item_id, lot_number = "LOT-04", quantity_available= 30, priority_rank = 1 ),
            
            # reserve stock at staging stage bravo 

            InventoryBatch(base_id= staging.base_id, item_id = medkit.item_id, lot_number = "LOT-05" , quantity_available = 50, priority_rank =1),

            InventoryBatch(base_id= staging.base_id, item_id= ammo_crate.item_id, lot_number = "LOT-06", quantity_available= 60, priority_rank = 56)       
        ]
        db.add_all(batches)
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    OrmBase.metadata.create_all(bind=engine)
    seed_theater_if_empty()
    seed_inventory_if_empty()
    yield


app = FastAPI(title="Aegis Logistics Engine", version="0.2.0", lifespan=lifespan)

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

@app.get("/api/v1/inventory/items",response_model=list[SupplyItemOut])
def list_supply_items (db:Session=Depends(get_db)):
    return db.scalars(select(SupplyItem).order_by(SupplyItem.item_id)).all()

@app.get("/api/v1/inventory/bases/{base_id}", response_model=list[InventoryBatchOut])
def get_base_inventory(base_id:int,db:Session=Depends(get_db)):
    base= db.get(MilitaryBase,base_id)
    if not base:
        raise HTTPException(status_code=404, detail="inventory not found")

@app.post("/api/v1/inventory/reserve", response_model=StockReservationOut)
def reserve_stock(payload : StockReservationIn, db:Session= Depends(get_db)):
    base = db.get(MilitaryBase,payload.base_id)
    if not base:
        raise HTTPException(status_code=404, detail="base is not available")
    item = db.scalar(select(SupplyItem).where(SupplyItem.sku== payload.item_sku))
    if not item:
        raise HTTPException(status_code=404, detail="item not available")
    stmt = (
        select(InventoryBatch).where(InventoryBatch.base_id==payload.base_id, InventoryBatch.item_id==item.item_id, InventoryBatch.quantity_available>0,).order_by(InventoryBatch.priority_rank.asc(), InventoryBatch.batch_id.asc()).with_for_update(skip_locked=True)
        
    )
    locked_batches = db.scalars(stmt).all()

    remaining_need = payload.quantity
    allocations :list[AllocatedBatchDetails]=[]

    for batch in locked_batches:
        if remaining_need==0:
            break
        take = min(batch.quantity_available,remaining_need)
        batch.quantity_available-=take
        batch.quantity_reserved+=take
        remaining_need-=take

        allocations.append(
            AllocatedBatchDetails(
                batch_id=batch.batch_id,
                lot_number=batch.lot_number,
                reserved_now=take,
                remaining_available=batch.quantity_available,
            )
        )

        if remaining_need>0:
            db.rollback()
            raise HTTPException(
                status_code=409, detail="stuff not available as per need"

            )
        db.commit()

        total_weight_tonnes = round((payload.quantity*item.unit_weight_kg)/1000.0,4)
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

    cargo_tonnes, _ = reserve_stock(db, origin, item, payload.quantity)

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

