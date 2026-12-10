from pydantic import BaseModel, ConfigDict, Field

class BaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    base_id:int
    code:str
    name:str
    echelon_type:str
    parent_base_id:int|None
    latitude:float
    longitude:float
    status:str

class CorridorOut(BaseModel):
    model_config= ConfigDict(from_attributes=True)
    corridor_id:int
    code:str
    from_base_id:int
    to_base_id:int
    distance_km:float
    max_tonnage:float
    threat_score:float
    status: str
class ThreatUpdateIn(BaseModel):
    threat_score:float = Field(ge=0.0, le=1.0, description="risk score b/w 0 and 1")

class TheaterTopologyOut(BaseModel):
    bases:list[BaseOut]
    corridors:list[CorridorOut]

class SupplyItemOut(BaseModel):
    model_config=ConfigDict(alias_generator=True)
    item_id:int
    sku:str
    name:str
    category:str
    unit_weight_kg:float

class InventoryBatchOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    batch_id:int
    base_id:int
    item_id:int
    lot_number:str
    quantity_available:int
    quantity_reserved:int
    priority_rank:int

class StockReservationIn(BaseModel):
    base_id:int
    item_sku:str
    quantity:int=Field(gt=0, description="no of units to reserve")

class AllocatedBatchDetails(BaseModel):
    batch_id:int
    lot_number:str
    reserved_now:int
    remaining_available:int

class StockReservationOut(BaseModel):
    base_id:int
    item_sku:str
    total_reserved:int
    total_weight_tonnes:float
    allocations:list[AllocatedBatchDetails]

class ConvoyDispatchin(BaseModel):
    callsign: str = Field(min_length=2, max_length=30)
    origin_base_id: int
    destination_base_id: int
    item_sku: str
    quantity: int = Field(gt=0)
    threat_weight: float = Field(default=5.0, ge=0.0, le=50.0)

class ConvoyMissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    mission_id: int
    callsign: str
    origin_base_id: int
    destination_base_id: int
    item_id: int
    quantity: int
    cargo_tonnes: float
    threat_weight: float
    route_corridor_ids: list[int]
    route_corridor_codes: list[str]
    total_distance_km: float
    weighted_cost: float
    status: str


class StrikeWithRerouteOut(BaseModel):
    corridor: CorridorOut
    affected_missions: list[ConvoyMissionOut]

class DoctrineChunkIn(BaseModel):
    
    code:str = Field(min_length=2, max_length= 40)
    title:str = Field(min_length=3, max_length=120)

    content:str = Field(min_length=10)
    
class DoctrineChunkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chunk_id :int 
    code:str
    title:str
    content:str

class AdvisorQueryIn(BaseModel):
    question:str = Field(min_length=3, max_length= 500)
    top_k :int = Field(default=2, ge=1, le=5)

class MatchedDoctrineOut(BaseModel):
    code:str
    title:str
    content:str
    similarity:float

class AdvisorResponseOut(BaseModel):
    question :str 
    retrieved_doctrine : list[MatchedDoctrineOut]
    live_corridor_alerts:list[str]
    live_convoy_alerts :list[str]
    recommendation:str

