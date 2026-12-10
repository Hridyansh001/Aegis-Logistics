from sqlalchemy import Double , ForeignKey, String, Integer, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import OrmBase
from pgvector.sqlalchemy import VECTOR
from app.embeddings import EMBEDDING_DIM

class MilitaryBase(OrmBase):
    __tablename__= "bases"
    base_id : Mapped[int]= mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20),nullable=False,unique=True)
    name : Mapped[str]= mapped_column(String(100),nullable=False)
    echelon_type : Mapped[str]= mapped_column(String(30),nullable=False)
    parent_base_id:Mapped[int | None]=mapped_column( ForeignKey("bases.base_id"),nullable=True)
    latitude :Mapped[float]= mapped_column(Double, nullable=False)
    longitude :Mapped[float] = mapped_column(Double, nullable=False)
    status :Mapped[str]= mapped_column(String(20), default="Active",nullable=False)

class Corridor(OrmBase):
    __tablename__ = "corridors"
    corridor_id :Mapped[int]= mapped_column(primary_key=True, autoincrement=True)
    code:Mapped[str] = mapped_column(String(30),unique=True, nullable= False)
    from_base_id:Mapped[int]= mapped_column(ForeignKey("bases.base_id"),nullable=False)
    to_base_id:Mapped[int] = mapped_column(ForeignKey("bases.base_id"), nullable=False)
    distance_km :Mapped[float] = mapped_column(Double, nullable=False)
    max_tonnage:Mapped[float] = mapped_column(Double,nullable=False)
    threat_score :Mapped[float]= mapped_column(Double, default=0.0,nullable=False)
    status :Mapped[str] = mapped_column(String(20),default="OPEN", nullable=False)
    
class SupplyItem(OrmBase):
    __tablename__="supply_items"
    item_id:Mapped[int]= mapped_column(primary_key=True,autoincrement=True)
    sku:Mapped[str]=mapped_column(String(30), unique=True, nullable=False)
    name:Mapped[str] = mapped_column(String(100),nullable=False)
    category:Mapped[str]= mapped_column(String(30),nullable=False)
    unit_weight_kg:Mapped[Double]= mapped_column(Double,nullable=False)

class InventoryBatch(OrmBase):
    __tablename__ = "inventory_batches"

    batch_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    base_id: Mapped[int] = mapped_column(ForeignKey("bases.base_id"), nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey("supply_items.item_id"), nullable=False)
    lot_number: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_reserved: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    priority_rank: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

class ConvoyMission(OrmBase):
    __tablename__="convoy_missions"

    mission_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    callsign: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    origin_base_id: Mapped[int] = mapped_column(ForeignKey(MilitaryBase.base_id), nullable=False)
    destination_base_id: Mapped[int] = mapped_column(ForeignKey(MilitaryBase.base_id), nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey(SupplyItem.item_id), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    cargo_tonnes: Mapped[float] = mapped_column(Double, nullable=False)
    threat_weight: Mapped[float] = mapped_column(Double, default=5.0, nullable=False)
    route_corridor_ids: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    route_corridor_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    total_distance_km: Mapped[float] = mapped_column(Double, nullable=False)
    weighted_cost: Mapped[float] = mapped_column(Double, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="DISPATCHED", nullable=False)

class DoctrineChunk(OrmBase):
    __tablename__ = "doctrine_chunks"

    chunk_id:Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code:Mapped[str]= mapped_column(String(40), unique=True, nullable=False)
    title:Mapped[str]= mapped_column(String(120), unique= True, nullable= False)
    content :Mapped[str] = mapped_column(Text, nullable= False)
    embedding:Mapped[list[float]]= mapped_column(VECTOR(EMBEDDING_DIM), nullable=False)
    