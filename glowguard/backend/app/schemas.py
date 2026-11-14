from typing import Optional
from pydantic import BaseModel, Field


class ProfileIn(BaseModel):
    free_text: str = Field("", max_length=2000, description="Describe your skin in your own words")
    skin_type: Optional[str] = Field(None, pattern="^(oily|dry|combination|normal|sensitive)$")
    concerns: list[str] = Field(default_factory=list, max_length=7)
    budget: Optional[float] = Field(None, ge=0, le=10000)
    routine: list[str] = Field(default_factory=list, max_length=30, description="Ingredients/actives you already use")
    top_k: int = Field(5, ge=1, le=10)
