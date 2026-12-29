"""Semantic intent parser translating user instructions into organization rules."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.models.classification_result import CLASSIFICATION_CATEGORIES
from app.models.organization_plan import OrganizationIntent, OrganizationRule
from app.services.ollama_client import DEFAULT_MODEL_NAME, OllamaClient

logger = logging.getLogger(__name__)

_ALLOWED_CATEGORY_LOOKUP = {cat.lower(): cat for cat in CLASSIFICATION_CATEGORIES}

# Never include document contents in the intent system prompt.
INTENT_SYSTEM_PROMPT = (
    "You are a careful intent parser for Sortsmith, a local file organization planner.\n"
    "Your ONLY task is to translate the user's natural-language organization request "
    "into a JSON object describing logical destination folders and matching rules.\n\n"
    "Allowed classification categories for rule matching:\n"
    + "\n".join(f"- {cat}" for cat in CLASSIFICATION_CATEGORIES)
    + "\n\n"
    "Rules:\n"
    "1. Use simple logical folder names (e.g., \"Finance\", \"Education\", \"Development\").\n"
    "   Do NOT return absolute paths, drive letters, backslashes, or '..'.\n"
    "2. Do NOT generate executable code, shell commands, deletions, or file moves.\n"
    "3. Match rules using allowed categories, filename/explanation keywords, and/or "
    "lowercase extensions with leading dots (e.g., \".pdf\").\n"
    "4. If the instruction is too vague or ambiguous to infer clear folders, set "
    "\"ambiguous\": true and leave \"rules\" empty or include a warning.\n\n"
    "Respond ONLY with a single JSON object matching this schema:\n"
    "{\n"
    '  "summary": "<one short sentence summarizing requested structure>",\n'
    '  "ambiguous": <true or false>,\n'
    '  "warnings": ["<optional warning>"],\n'
    '  "rules": [\n'
    "    {\n"
    '      "target_folder": "<logical folder name>",\n'
    '      "categories": ["<allowed category>"],\n'
    '      "keywords": ["<optional lowercase keyword>"],\n'
    '      "extensions": ["<optional .ext>"],\n'
    '      "description": "<short reason for matching>"\n'
    "    }\n"
    "  ]\n"
    "}"
)


def _normalize_string_list(raw: Any, *, lowercase: bool = False) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    items: list[str] = []
    for entry in raw:
        if not isinstance(entry, str):
            continue
        cleaned = entry.strip()
        if not cleaned:
            continue
        items.append(cleaned.lower() if lowercase else cleaned)
    return tuple(dict.fromkeys(items))


def parse_intent_response(raw_response: str) -> OrganizationIntent:
    """Strictly validate an LLM JSON response into an `OrganizationIntent`."""
    if not raw_response or not raw_response.strip():
        raise ValueError("Intent parser received an empty model response.")

    try:
        data = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Intent parser received malformed JSON: {exc.msg}.") from exc

    if not isinstance(data, dict):
        raise ValueError("Intent response must be a JSON object.")

    raw_summary = data.get("summary", "")
    summary = raw_summary.strip()[:240] if isinstance(raw_summary, str) else ""
    ambiguous = bool(data.get("ambiguous", False)) if isinstance(data.get("ambiguous"), bool) else False
    warnings = list(_normalize_string_list(data.get("warnings")))

    raw_rules = data.get("rules")
    if not isinstance(raw_rules, list):
        raise ValueError("Intent response is missing a 'rules' list.")

    parsed_rules: list[OrganizationRule] = []
    for entry in raw_rules:
        if not isinstance(entry, dict):
            raise ValueError("Each intent rule must be a JSON object.")

        target_folder = entry.get("target_folder")
        if not isinstance(target_folder, str) or not target_folder.strip():
            raise ValueError("Each intent rule must include a non-empty 'target_folder'.")

        # Preserve raw target_folder so PlanGenerator explicitly validates and flags unsafe names.
        raw_cats = _normalize_string_list(entry.get("categories"))
        valid_cats: list[str] = []
        for cat in raw_cats:
            matched = _ALLOWED_CATEGORY_LOOKUP.get(cat.lower())
            if matched:
                valid_cats.append(matched)
            else:
                warnings.append(f"Ignored disallowed category '{cat}' in rule '{target_folder.strip()}'.")

        keywords = _normalize_string_list(entry.get("keywords"), lowercase=True)
        raw_exts = _normalize_string_list(entry.get("extensions"), lowercase=True)
        extensions = tuple(ext if ext.startswith(".") else f".{ext}" for ext in raw_exts)
        description = (
            entry["description"].strip()[:200]
            if isinstance(entry.get("description"), str)
            else ""
        )

        parsed_rules.append(
            OrganizationRule(
                target_folder=target_folder.strip(),
                categories=tuple(dict.fromkeys(valid_cats)),
                keywords=keywords,
                extensions=extensions,
                description=description,
            )
        )

    if not parsed_rules:
        ambiguous = True
        if not warnings:
            warnings.append("No concrete organization rules could be extracted from the instruction.")

    return OrganizationIntent(
        summary=summary or "Proposed organization plan",
        rules=tuple(parsed_rules),
        ambiguous=ambiguous,
        warnings=tuple(dict.fromkeys(warnings)),
    )


class IntentParser:
    """Parses natural-language organization requests using local Ollama."""

    def __init__(self, ollama_client: OllamaClient | None = None) -> None:
        self.client = ollama_client or OllamaClient()

    def parse(self, instruction: str, *, model: str | None = None) -> OrganizationIntent:
        cleaned = instruction.strip()
        if not cleaned:
            raise ValueError("Organization instruction cannot be empty.")

        target_model = (model or self.client.model or DEFAULT_MODEL_NAME).strip()
        raw_reply = self.client.chat(
            system_prompt=INTENT_SYSTEM_PROMPT,
            user_prompt=f"User organization request:\n{cleaned}",
            model=target_model,
            json_format=True,
        )
        intent = parse_intent_response(raw_reply)
        logger.info(
            "Parsed intent with %d rule(s), ambiguous=%s",
            len(intent.rules),
            intent.ambiguous,
        )
        return intent

