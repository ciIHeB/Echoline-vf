from typing import Any, Optional
from pydantic import BaseModel


class APIResponse(BaseModel):
    success: bool = True
    message: Optional[str] = None
    count: Optional[int] = None
    result: Optional[Any] = None
    results: Optional[list[Any]] = None