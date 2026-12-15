
from typing import Literal
from pydantic import BaseModel, Field


class OrderRequest(BaseModel):
    order_id: str = Field(min_length=1)
    customer: str = Field(min_length=1)

    pickup_lat: float = Field(ge=-90, le=90)
    pickup_lon: float = Field(ge=-180, le=180)

    drop_lat: float = Field(ge=-90, le=90)
    drop_lon: float = Field(ge=-180, le=180)

    weight_kg: float = Field(gt=0)
    volume_m3: float = Field(gt=0)

    temp_controlled: bool
    hazmat: bool

    priority: Literal["express", "standard"]
class BatchOrderRequest(BaseModel):
    orders: list[OrderRequest] = Field(min_length=1)