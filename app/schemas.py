from pydantic import BaseModel, ConfigDict,Field

class baseout(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    base_id:int
    code:str
    name:str
    echelon_type:str
    parent_base_id:int
    latitude:float
    logitude:float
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
class threatscore(BaseModel):
    threat_score:float = Field(ge=0.0, le=1.0, description="risk score b/w 0 and 1")

class threattopologyout(BaseModel):
    bases:list[baseout]
    corridors:list[CorridorOut]
    



    