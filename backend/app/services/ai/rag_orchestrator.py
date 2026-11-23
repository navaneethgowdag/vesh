"""
TailorBird RAG Orchestrator & Conversational Wardrobe Intelligence.
Orchestrates hybrid retrieval:
1. User-scoped structured retrieval (wardrobe items, colors, wear frequency, preferences, lifestyle).
2. Semantic retrieval from the fashion knowledge base (capsule rules, dress codes, fabric care, color theory).
3. LLM synthesis with bounded context, anti-hallucination guardrails, and citation tracking.
"""

import re
import json
import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.clothing import Clothing
from app.models.user_preference import UserPreference
from app.services.wardrobe_gap_service import WardrobeGapService
from app.services.ai.vector_repository import VectorRepository
from app.services.ai.llm_provider import get_llm_provider, LLMProvider
from app.core.config import settings

logger = logging.getLogger(__name__)


class RAGOrchestrator:
    def __init__(self, db: Session, llm_provider: Optional[LLMProvider] = None):
        self.db = db
        self.vector_repo = VectorRepository(db=db)
        self.llm = llm_provider or get_llm_provider()
        self.gap_service = WardrobeGapService(db=db)

    def _get_user_context(self, user_id: UUID) -> Dict[str, Any]:
        """Gathers user-scoped structured context for retrieval grounding."""
        # 1. Clothing items
        raw_items = (
            self.db.query(Clothing)
            .filter(Clothing.user_id == user_id)
            .all()
        )
        items = [
            i for i in raw_items
            if not getattr(i, "review_required", False)
            and getattr(i, "processing_status", "completed") not in ("queued", "processing", "ready_for_review", "manual_review_required", "failed")
        ]

        # 2. Preferences & Lifestyle
        pref = self.db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
        fits_dict = pref.preferred_fits if (pref and isinstance(pref.preferred_fits, dict)) else {}
        shopping_dict = pref.shopping_preferences if (pref and isinstance(pref.shopping_preferences, dict)) else {}

        # 3. Gap Analysis
        gap_data = self.gap_service.analyze_wardrobe(user_id=user_id)

        # Inventory summary
        sample_garments = [
            f"{i.color or 'Neutral'} {i.name or i.category or 'Garment'}" + (f" ({i.fabric_type})" if getattr(i, "fabric_type", None) else "")
            for i in items[:12]
        ]

        return {
            "total_items": len(items),
            "sample_owned_items": sample_garments,
            "category_distribution": gap_data.get("category_distribution", {}),
            "formality_distribution": gap_data.get("formality_distribution", {}),
            "color_distribution": gap_data.get("color_distribution", {}),
            "gaps": [
                {
                    "title": g.get("title"),
                    "priority": g.get("priority"),
                    "category": g.get("category"),
                    "reason": g.get("reason"),
                }
                for g in gap_data.get("gaps", [])[:4]
            ],
            "lifestyle": {
                "preferred_styles": pref.preferred_styles if pref else ["smart_casual", "classic"],
                "preferred_colors": pref.preferred_colors if pref else ["Navy", "Charcoal", "White"],
                "avoided_colors": fits_dict.get("avoided_colors", []),
                "budget_tier": fits_dict.get("budget_preference") or shopping_dict.get("budget_tier") or "mid_range",
                "occupation": fits_dict.get("occupation", "Professional"),
                "work_mode": fits_dict.get("work_mode", "Hybrid"),
            },
        }

    def answer_wardrobe_query(self, user_id: UUID, query: str) -> Dict[str, Any]:
        """
        Executes grounded RAG pipeline:
        - Retrieves authenticated user wardrobe state.
        - Semantically retrieves relevant fashion principles.
        - Prompts LLM with strict context boundaries.
        - Parses answer and returns citations, pairing suggestions, and metadata.
        """
        clean_query = query.strip()
        if not clean_query:
            return {
                "answer": "Please ask a question regarding your wardrobe, styling, gaps, or occasion advice.",
                "citations": [],
                "suggested_pairings": [],
                "related_gaps": [],
                "suggested_followups": [
                    "What are the top 3 gaps in my wardrobe?",
                    "How can I style my clothes for a business casual setting?",
                    "Which colors should I add to my rotation?",
                ],
                "provider": self.llm.provider_name,
                "model": self.llm.model_name,
            }

        # 1. Retrieve user wardrobe context
        user_ctx = self._get_user_context(user_id)

        # 2. Retrieve semantic knowledge chunks
        relevant_chunks = self.vector_repo.search_similar_chunks(
            query=clean_query,
            top_k=settings.RAG_TOP_K,
            similarity_threshold=settings.RAG_SIMILARITY_THRESHOLD,
        )

        knowledge_context = "\n\n".join(
            f"SOURCE: {c['citation']}\nCONTENT: {c['content']}"
            for c in relevant_chunks
        )
        if not knowledge_context:
            knowledge_context = "No specific styling rules retrieved for this query. Apply universal classic menswear/womenswear principles."

        # 3. Construct bounded prompts
        system_prompt = (
            "You are TailorBird's Master Fashion Stylist and Wardrobe Architect. "
            "You provide sophisticated, luxury-editorial styling guidance tailored directly to the user's actual closet.\n\n"
            "STRICT RULES:\n"
            "1. GROUNDING: Only refer to items the user actually owns from the provided wardrobe data. Never hallucinate items they don't own.\n"
            "2. CITATIONS: Ground your styling logic in the provided Fashion Knowledge sources. Cite them using bracket notation, e.g. [TailorBird Editorial Guild — 70/30 Foundation].\n"
            "3. NO FAKE PRODUCTS: Never fabricate store URLs, affiliate links, or prices. When recommending what to acquire, describe garment types, materials, and colors.\n"
            "4. PAIRINGS: Whenever recommending a gap or styling tip, explicitly explain how it pairs with at least 2 of their owned garments.\n"
            "5. TONE: Eloquent, concise, authoritative, editorial fashion luxury (inspired by NUVE Studio & Kinfolk)."
        )

        user_prompt = f"""
USER QUESTION:
"{clean_query}"

USER'S WARDROBE DATA:
- Total Items Owned: {user_ctx['total_items']}
- Sample Owned Items: {', '.join(user_ctx['sample_owned_items']) if user_ctx['sample_owned_items'] else 'Wardrobe is empty'}
- Category Distribution: {json.dumps(user_ctx['category_distribution'])}
- Formality Distribution: {json.dumps(user_ctx['formality_distribution'])}
- Color Distribution: {json.dumps(user_ctx['color_distribution'])}
- Identified Wardrobe Gaps: {json.dumps(user_ctx['gaps'])}
- Lifestyle Profile: {json.dumps(user_ctx['lifestyle'])}

RETRIEVED FASHION KNOWLEDGE & PRINCIPLES:
{knowledge_context}

Provide your expert answer addressing the question directly. Include specific pairing suggestions with their owned items and cite the relevant styling principles.
"""

        # 4. Generate response
        raw_response = self.llm.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.3,
            max_tokens=900,
        )

        # 5. Extract citations and pairings
        citations = [c["citation"] for c in relevant_chunks]
        # Also extract any citations mentioned in text if matching bracket pattern
        bracket_cites = re.findall(r"\[([A-Za-z0-9\s—–\-\.,]+)\]", raw_response)
        for bc in bracket_cites:
            if "TailorBird" in bc or "Protocol" in bc or "Guild" in bc:
                formatted = f"[{bc}]"
                if formatted not in citations:
                    citations.append(formatted)

        # Extract suggested pairings from user's sample items
        suggested_pairings: List[str] = []
        for sample_item in user_ctx["sample_owned_items"][:5]:
            if any(word.lower() in raw_response.lower() for word in sample_item.split() if len(word) > 3):
                suggested_pairings.append(sample_item)

        # Contextual follow-up suggestions
        followups = [
            "What specific colors should I look for in my next purchase?",
            "How can I rotate my existing clothes to prevent wear tear?",
            "What footwear would elevate my casual outfits?",
        ]

        return {
            "answer": raw_response,
            "citations": citations[:4],
            "suggested_pairings": suggested_pairings[:4],
            "related_gaps": [g["title"] for g in user_ctx["gaps"] if g.get("title")],
            "suggested_followups": followups,
            "provider": self.llm.provider_name,
            "model": self.llm.model_name,
        }
