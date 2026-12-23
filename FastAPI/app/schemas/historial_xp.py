from pydantic import BaseModel, ConfigDict
from datetime import datetime

class HistorialXpBase(BaseModel):
    cantidad_xp: int
    motivo: str

class HistorialXpCreate(HistorialXpBase):
    usuario_id: int

class HistorialXpResponse(HistorialXpBase):
    id: int
    usuario_id: int
    fecha: datetime

    model_config = ConfigDict(from_attributes=True)
