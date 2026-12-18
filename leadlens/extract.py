"""Hybrid extraction: rules first, LLM second, rules win on exact fields."""

from __future__ import annotations

from . import llm, rules
from .llm import LLMConfig, LLMError, Transport
from .schema import Lead

# Fields with a fixed shape that regex reads more reliably than a model.
EXACT_FIELDS = ("phone", "email")


def merge(rule_lead: Lead, llm_lead: Lead) -> Lead:
    """Combine both results. Exact fields come from rules when rules found them."""
    merged = llm_lead.model_copy(deep=True)
    for name in EXACT_FIELDS:
        value = getattr(rule_lead, name)
        if value:
            setattr(merged, name, value)
    if not merged.products and rule_lead.products:
        merged.products = rule_lead.products
    if merged.location is None:
        merged.location = rule_lead.location
    # Agreement between the two layers raises confidence; disagreement lowers it.
    agree = sum(
        getattr(rule_lead, f) is not None and getattr(rule_lead, f) == getattr(llm_lead, f)
        for f in ("company", "phone", "email")
    )
    merged.confidence = round(min(1.0, llm_lead.confidence * 0.8 + 0.1 * agree), 2)
    return merged.fill_missing()


def extract_lead(text: str, catalogue: list[str] | None = None, config: LLMConfig | None = None,
                 transport: Transport | None = None) -> tuple[Lead, str]:
    """Extract a lead and report which engine produced it: "hybrid", "rules" or "rules (llm failed)"."""
    rule_lead = rules.extract(text, catalogue)
    config = config or LLMConfig()

    if transport is None and not config.enabled:
        return rule_lead, "rules"
    if not text.strip():
        return rule_lead, "rules"

    try:
        llm_lead = llm.extract(text, config=config, transport=transport, hint=rule_lead)
    except LLMError:
        return rule_lead, "rules (llm failed)"
    return merge(rule_lead, llm_lead), "hybrid"
