from pydantic import BaseModel, Field
from typing import Dict, List
from enum import Enum

class domain_result_model(BaseModel):
    domain: str
    confidence: float

class tagging_result_model(BaseModel):
    domain: str = Field(description="The domain of the document: Financial or Legal")
    primary_tag: str = Field(description="Document subcategory like Invoice, Income Statement, Litigation")
    secondary_tags: Dict[str, str] = Field(description="Dictionary of secondary tags")
    keywords: List[str] = Field(min_length=10, max_length=15, description="10-15 unique keywords")

class LLMProvider(str, Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
