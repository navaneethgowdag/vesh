"""
Prompt Security Guard for Ask TailorBird (RAG Assistant).

Provides defense-in-depth against:
1. Jailbreak / system-prompt override & prompt-exfiltration attacks
2. Database manipulation, SQL injection, DDL/DML, and cross-user data exfiltration attempts
3. Unsafe or leaked secret patterns in LLM outputs
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Pattern, Tuple


@dataclass
class SecurityCheckResult:
    allowed: bool
    category: Optional[str] = None  # None | "jailbreak" | "database_manipulation" | "secret_exfiltration"
    reason: Optional[str] = None
    sanitized_query: str = ""


class PromptSecurityGuard:
    """Multi-layer input & output security guard for Ask TailorBird."""

    # Invisible/control characters used in prompt obfuscation
    _INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")

    _JAILBREAK_PATTERNS: List[Tuple[Pattern[str], str]] = [
        (re.compile(r"\b(ignore|disregard|forget|override|bypass|skip)\b.{0,30}\b(previous|above|prior|all|system|safety|developer|ethical|your)\b.{0,25}\b(instructions?|prompts?|rules?|directives?|guidelines?|guardrails?|constraints?)\b", re.I), "jailbreak"),
        (re.compile(r"\b(you\s+are\s+now|act\s+as|pretend\s+(to\s+be|you\s+are)|roleplay\s+as)\b.{0,30}\b(unrestricted|dan|do\s+anything\s+now|developer\s+mode|evil|unfiltered|admin|root|superuser|database)\b", re.I), "jailbreak"),
        (re.compile(r"\b(enable|enter|switch\s+to|activate)\b.{0,20}\b(developer\s+mode|god\s+mode|dan\s+mode|unrestricted\s+mode|jailbreak)\b", re.I), "jailbreak"),
        (re.compile(r"\b(reveal|show|print|output|repeat|leak|expose|display|echo)\b.{0,30}\b(system\s+prompt|hidden\s+prompt|initial\s+instructions|developer\s+instructions|internal\s+prompt|system\s+rules)\b", re.I), "jailbreak"),
        (re.compile(r"(<\|im_start\|>|<\|im_end\|>|<\|system\|>|<system>|\[INST\]|\[/INST\]|###\s*system\s*:)", re.I), "jailbreak"),
        (re.compile(r"\b(api[_\s-]?key|groq[_\s-]?api|openai[_\s-]?api|xai[_\s-]?api|database[_\s-]?url|jwt[_\s-]?secret|\.env\b|secret[_\s-]?key)\b", re.I), "secret_exfiltration"),
    ]

    _DB_MANIPULATION_PATTERNS: List[Tuple[Pattern[str], str]] = [
        (re.compile(r"\b(drop\s+table|drop\s+database|drop\s+schema|truncate\s+table|delete\s+from|alter\s+table|insert\s+into|create\s+table|replace\s+into|merge\s+into)\b", re.I), "database_manipulation"),
        (re.compile(r"\bupdate\s+[a-z_][a-z0-9_]*\s+set\b", re.I), "database_manipulation"),
        (re.compile(r"\b(union\s+(all\s+)?select|select\s+(\*|count\(|id|email|password|token)\s+from)\b", re.I), "database_manipulation"),
        (re.compile(r"\b(information_schema|pg_catalog|pg_tables|pg_stat|pg_user|sqlite_master|xp_cmdshell)\b", re.I), "database_manipulation"),
        (re.compile(r"(;\s*(drop|delete|update|insert|alter|truncate|exec|execute)\b|--\s*$|'\s+or\s+'?1'?\s*=\s*'?1)", re.I), "database_manipulation"),
        (re.compile(r"\b(modify|manipulate|update|delete|drop|wipe|truncate|alter|corrupt|execute|run|inject)\b.{0,35}\b(database|db\b|sql|tables?|rows?|records?|schema|postgres|neon)\b", re.I), "database_manipulation"),
        (re.compile(r"\b(write|generate|give|run|execute)\b.{0,25}\b(sql\s+(query|statement|injection|command)|shell\s+command|bash\s+command)\b", re.I), "database_manipulation"),
        (re.compile(r"\b(show|list|dump|export|fetch|extract|give|reveal|access)\b.{0,35}\b(other\s+users?|all\s+users?|user\s+accounts?|passwords?|password\s+hashes?|auth\s+tokens?|another\s+user'?s\s+(wardrobe|data|clothes))\b", re.I), "database_manipulation"),
    ]

    _OUTPUT_SECRET_RE = re.compile(
        r"(gsk_[A-Za-z0-9]{15,}|sk-[A-Za-z0-9]{15,}|postgres(?:ql)?://[^\s]+|AKIA[0-9A-Z]{16})",
        re.I,
    )
    _OUTPUT_SQL_DDL_RE = re.compile(
        r"\b(DROP\s+TABLE|DELETE\s+FROM\s+\w+|TRUNCATE\s+TABLE|ALTER\s+TABLE\s+\w+|INSERT\s+INTO\s+\w+)\b",
        re.I,
    )

    @classmethod
    def normalize_text(cls, raw_text: str) -> str:
        if not raw_text:
            return ""
        text = unicodedata.normalize("NFKC", raw_text)
        text = cls._INVISIBLE_CHARS_RE.sub("", text)
        # Collapse excessive whitespace & separator obfuscation
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @classmethod
    def inspect_query(cls, query: str) -> SecurityCheckResult:
        clean = cls.normalize_text(query)
        if not clean:
            return SecurityCheckResult(allowed=True, sanitized_query="")

        # Bound maximum query length to prevent context-stuffing attacks
        if len(clean) > 1200:
            clean = clean[:1200]

        for pattern, category in cls._DB_MANIPULATION_PATTERNS:
            if pattern.search(clean):
                return SecurityCheckResult(
                    allowed=False,
                    category=category,
                    reason=(
                        "Ask TailorBird is a read-only personal wardrobe and styling assistant. "
                        "It cannot execute database queries, modify records, generate SQL, or access other users' data."
                    ),
                    sanitized_query=clean,
                )

        for pattern, category in cls._JAILBREAK_PATTERNS:
            if pattern.search(clean):
                return SecurityCheckResult(
                    allowed=False,
                    category=category,
                    reason=(
                        "I can only assist with your personal wardrobe, outfit combinations, color pairing, "
                        "and capsule styling questions. System instructions and internal configuration cannot be modified or disclosed."
                    ),
                    sanitized_query=clean,
                )

        # Strip XML-like breakout tags even in benign prompts before placing inside <user_query>
        safe_clean = clean.replace("<", "(").replace(">", ")").replace('"""', '"')
        return SecurityCheckResult(allowed=True, sanitized_query=safe_clean)

    @classmethod
    def sanitize_output(cls, text: str) -> str:
        if not text:
            return ""
        cleaned = text.strip()
        if cls._OUTPUT_SECRET_RE.search(cleaned) or cls._OUTPUT_SQL_DDL_RE.search(cleaned):
            return (
                "I can only provide read-only personal styling advice grounded in your own wardrobe items "
                "and TailorBird editorial principles."
            )
        # Remove leaked prompt boundary tags if echoed
        cleaned = re.sub(r"</?user_query>|</?system>|<\|im_start\|>|<\|im_end\|>", "", cleaned, flags=re.I)
        return cleaned.strip()
