import heapq
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, Protocol

class CorridorLike(Protocol):
    corridor_id :int
    code:str
    from_base_id: int
    to_base_id: int
    distance_km: float
    max_tonnage: float
    threat_score: float
    status: str

@dataclass (frozen=True)
class routeplan:
    corridor_ids: list[int]
    corridor_codes: list[str]
    base_ids: list[int]
    total_distance_km: float
    total_weighted_cost: float

def find_tactical_route(
        corridors :Iterable[CorridorLike],
        start_base_id:int,
        goal_base_id: int,
        required_tonnes: float,
        threat_weight: float = 5.0,
)-> routeplan | None:
    if required_tonnes<0 or threat_weight<0:
        raise ValueError("the weight is below 0 ")
    if start_base_id== goal_base_id:      # means that the start base id is only goal base id so the best route plan would be empty

        return routeplan(
            corridor_ids=[],
            corridor_codes=[],
            base_ids=[start_base_id],
            total_distance_km=0.0,
            total_weighted_cost=0.0
        )
    adj: dict[int , list[CorridorLike]]= defaultdict(list)
    for corridor in corridors:
        if corridor.status == "COMPROMISED":
            continue
        if corridor.max_tonnage<required_tonnes:
            continue
        adj[corridor.from_base_id].append(corridor)
    heap : list[tuple[float,int]]=[(0.0,start_base_id)]
    best_cost: dict[int, float]= [(start_base_id,0.0)]
    prev:dict[int, tuple[int, CorridorLike]]={}

    while heap:
        cost, node = heapq.heappop(heap)
        if cost>best_cost.get(node,float("inf")):
            continue
        if node == goal_base_id:
            break

        for edge in adj[node]:
            step_cost =edge.distance_km*(1.0+threat_weight*edge.threat_score)
            next_cost = cost+step_cost
            if next_cost<best_cost.get(edge.to_base_id,float("inf")):
                best_cost[edge.to_base_id]=next_cost
                prev[edge.to_base_id]=(node,edge)
                heapq.heappush(heap,(next_cost,edge.to_base_id))
    
    if goal_base_id not in best_cost:
        return None
    edges:list[CorridorLike]=[]
    base_ids:list[int]=[goal_base_id]
    curr = goal_base_id
    while curr!=start_base_id:
        parent_base_id, edge = prev[curr]
        edges.append(edge)
        base_ids.append(parent_base_id)
        curr = parent_base_id
    
    edges.reverse()
    base_ids.reverse()

    return routeplan(
        corridor_ids=[e.corridor_id for e in edges],
        corridor_codes=[e.code for e in edges],
        base_ids=base_ids,
        total_distance_km=round(sum(e.distance_km for e in edges), 2),
        total_weighted_cost=round(best_cost[goal_base_id], 2),
    )