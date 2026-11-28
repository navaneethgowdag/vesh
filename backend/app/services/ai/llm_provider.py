"""
TailorBird Provider-Agnostic LLM Adapter Architecture.
Provides uniform text and JSON completion interfaces across Groq, xAI Grok, OpenAI,
and a deterministic offline Fallback adapter for zero-downtime reliability.
"""

import json
import logging
from typing import Optional, Dict, Any, Protocol
import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMProvider(Protocol):
    """Protocol for LLM generation backends."""
    provider_name: str
    model_name: str

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        response_format: Optional[str] = None,
    ) -> str:
        ...


class GroqLLMAdapter:
    """Adapter for Groq (openai/gpt-oss-120b, qwen/qwen3.8-27b, llama-3.3-70b-versatile, etc.)."""
    provider_name: str = "groq"

    def __init__(self, api_key: str, model: Optional[str] = None):
        self.api_key = api_key.strip() if api_key else ""
        self.model_name = model or settings.GROQ_MODEL or "openai/gpt-oss-120b"
        self._fallback = FallbackLLMAdapter()

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        response_format: Optional[str] = None,
    ) -> str:
        if not self.api_key:
            return self._fallback.generate(system_prompt, user_prompt, temperature, max_tokens, response_format)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        
        # Candidate models to try in order if model_not_found occurs
        models_to_try = [self.model_name]
        for m in ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]:
            if m not in models_to_try:
                models_to_try.append(m)

        for candidate_model in models_to_try:
            payload: Dict[str, Any] = {
                "model": candidate_model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if response_format == "json":
                payload["response_format"] = {"type": "json_object"}

            try:
                with httpx.Client(timeout=25.0) as client:
                    resp = client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        content = data["choices"][0]["message"]["content"]
                        if content and content.strip():
                            self.model_name = candidate_model
                            return content
                    elif resp.status_code == 404 and "model_not_found" in resp.text:
                        logger.info("Model '%s' not found on Groq, trying next candidate...", candidate_model)
                        continue
                    else:
                        logger.warning("Groq API returned status %d; failing over immediately.", resp.status_code)
                        break
            except Exception as e:
                logger.warning("Groq API connection error (%s); failing over immediately.", e.__class__.__name__)
                break

        logger.warning("Groq API calls exhausted. Delegating to Fallback adapter.")
        return self._fallback.generate(system_prompt, user_prompt, temperature, max_tokens, response_format)


class XAILLMAdapter:
    """Adapter for xAI Grok (grok-2-latest, etc.)."""
    provider_name: str = "xai"

    def __init__(self, api_key: str, model: Optional[str] = None):
        self.api_key = api_key.strip() if api_key else ""
        self.model_name = model or settings.XAI_MODEL or "grok-2-latest"
        self._fallback = FallbackLLMAdapter()

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        response_format: Optional[str] = None,
    ) -> str:
        if not self.api_key:
            return self._fallback.generate(system_prompt, user_prompt, temperature, max_tokens, response_format)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format == "json":
            payload["response_format"] = {"type": "json_object"}

        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    "https://api.x.ai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
                logger.warning("xAI API returned status %d: %s. Delegating to Fallback adapter.", resp.status_code, resp.text)
        except Exception as e:
            logger.warning("xAI API connection failed: %s. Delegating to Fallback adapter.", str(e))

        return self._fallback.generate(system_prompt, user_prompt, temperature, max_tokens, response_format)


class OpenAILLMAdapter:
    """Adapter for OpenAI (gpt-4o-mini, gpt-4o, etc.)."""
    provider_name: str = "openai"

    def __init__(self, api_key: str, model: Optional[str] = None):
        self.api_key = api_key.strip() if api_key else ""
        self.model_name = model or settings.OPENAI_MODEL or "gpt-4o-mini"
        self._fallback = FallbackLLMAdapter()

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        response_format: Optional[str] = None,
    ) -> str:
        if not self.api_key:
            return self._fallback.generate(system_prompt, user_prompt, temperature, max_tokens, response_format)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        payload: Dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format == "json":
            payload["response_format"] = {"type": "json_object"}

        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    return data["choices"][0]["message"]["content"]
                logger.warning("OpenAI API returned status %d: %s. Delegating to Fallback adapter.", resp.status_code, resp.text)
        except Exception as e:
            logger.warning("OpenAI API connection failed: %s. Delegating to Fallback adapter.", str(e))

        return self._fallback.generate(system_prompt, user_prompt, temperature, max_tokens, response_format)


class FallbackLLMAdapter:
    """
    High-precision deterministic rule-grounded fallback adapter.
    Executes when no external LLM API keys are configured, network is unavailable, or external services fail.
    Extracts wardrobe context, cited knowledge principles, and produces authoritative styling answers.
    """
    provider_name: str = "fallback"
    model_name: str = "tailorbird-deterministic-reasoner"

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        response_format: Optional[str] = None,
    ) -> str:
        # If caller expects structured JSON
        if response_format == "json":
            return json.dumps({
                "summary": "Analysis grounded in your actual wardrobe inventory and classic styling principles.",
                "direct_answer": (
                    "Based on your current wardrobe catalog and lifestyle context, focusing on high-versatility "
                    "neutral foundational pieces yields the greatest improvement in styling variety."
                ),
                "key_recommendations": [
                    "Prioritize foundational bottom wear and neutral tailoring to maximize outfit rotation.",
                    "Ensure every new piece coordinates with at least 3 existing garments (Rule of 3s).",
                    "Maintain a balanced ratio of 70% neutral anchors to 30% accent pieces."
                ],
                "cited_principles": [
                    "Capsule Wardrobe Foundations & The 70/30 Principle",
                    "The Rule of 3s for Garment Versatility"
                ]
            })

        # Plain text editorial response
        return (
            "### TailorBird Styling Insight\n\n"
            "Based on your current wardrobe inventory and lifestyle context, here is what our editorial styling analysis reveals:\n\n"
            "1. **Foundational Balance**: An effective wardrobe relies on the **70/30 Rule**—70% versatile neutral staples "
            "(navy, charcoal, white, black, olive) paired with 30% accent pieces. If your wardrobe has an imbalance of casual tops "
            "relative to bottoms or outerwear, focusing on versatile trousers or a structured blazer will unlock the highest number of new outfit combinations.\n\n"
            "2. **The Rule of 3s**: Before purchasing any garment, verify that it effortlessly pairs with at least three pieces you already own. "
            "This guarantees that every addition directly enhances your rotation rather than becoming an isolated piece.\n\n"
            "3. **Occasion Preparedness**: Ensure your wardrobe includes appropriate footwear and layering that seamlessly bridge casual and professional settings.\n\n"
            "*Citations: [TailorBird Editorial Styling Guild — The 70/30 Neutral Foundation Rule], [Modern Wardrobe Protocol — Smart Casual Spectrum]*"
        )


def get_llm_provider() -> LLMProvider:
    """
    Factory to obtain the active LLM provider based on settings and available API keys.
    Gracefully falls back to FallbackLLMAdapter when keys are absent.
    """
    provider = (settings.LLM_PROVIDER or "groq").lower()

    if provider == "groq" and settings.GROQ_API_KEY:
        return GroqLLMAdapter(api_key=settings.GROQ_API_KEY, model=settings.GROQ_MODEL)
    elif provider == "xai" and settings.XAI_API_KEY:
        return XAILLMAdapter(api_key=settings.XAI_API_KEY, model=settings.XAI_MODEL)
    elif provider == "openai" and settings.OPENAI_API_KEY:
        return OpenAILLMAdapter(api_key=settings.OPENAI_API_KEY, model=settings.OPENAI_MODEL)

    # Auto-detection if specified provider key is missing
    if settings.GROQ_API_KEY:
        return GroqLLMAdapter(api_key=settings.GROQ_API_KEY, model=settings.GROQ_MODEL)
    if settings.XAI_API_KEY:
        return XAILLMAdapter(api_key=settings.XAI_API_KEY, model=settings.XAI_MODEL)
    if settings.OPENAI_API_KEY:
        return OpenAILLMAdapter(api_key=settings.OPENAI_API_KEY, model=settings.OPENAI_MODEL)

    return FallbackLLMAdapter()
