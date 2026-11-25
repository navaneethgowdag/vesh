from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class WardrobeGapItem(BaseModel):
    gap_id: Optional[str] = None
    category: str
    title: str
    priority: str
    reason: str
    evidence: str
    occasions: List[str] = Field(default_factory=list)
    suggested_garments: List[str] = Field(default_factory=list)
    suggested_item_type: Optional[str] = None
    existing_coverage: Optional[str] = None
    potential_combinations: List[str] = Field(default_factory=list)
    recommended_colors: List[str] = Field(default_factory=list)
    recommended_styles: List[str] = Field(default_factory=list)
    budget_suitability: Optional[str] = None
    citations: List[str] = Field(default_factory=list)
    confidence: float = 1.0


class WardrobeGapResponse(BaseModel):
    total_items: int
    category_distribution: Dict[str, int] = Field(default_factory=dict)
    formality_distribution: Dict[str, int] = Field(default_factory=dict)
    color_distribution: Dict[str, Any] = Field(default_factory=dict)
    occasions_distribution: Dict[str, int] = Field(default_factory=dict)
    wear_stats: Dict[str, int] = Field(default_factory=dict)
    gaps: List[WardrobeGapItem] = Field(default_factory=list)
    last_analyzed_at: str
    is_balanced: bool = False


class AskTailorBirdRequest(BaseModel):
    query: str


class StructuredStylistReply(BaseModel):
    summary: str
    recommendations: List[str] = Field(default_factory=list)
    wardrobe_pairings: List[str] = Field(default_factory=list)


class AskTailorBirdResponse(BaseModel):
    answer: str
    structured_reply: Optional[StructuredStylistReply] = None
    security_blocked: bool = False
    citations: List[str] = Field(default_factory=list)
    suggested_pairings: List[str] = Field(default_factory=list)
    related_gaps: List[str] = Field(default_factory=list)
    suggested_followups: List[str] = Field(default_factory=list)
    provider: str = "fallback"
    model: str = "tailorbird-reasoner"


class KnowledgeSourceItem(BaseModel):
    title: str
    category: Optional[str] = None
    source: Optional[str] = None
    summary: Optional[str] = None
    chunk_count: int = 0


class KnowledgeSourcesResponse(BaseModel):
    sources: List[KnowledgeSourceItem] = Field(default_factory=list)
