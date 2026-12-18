"""Fast, offline extraction with regular expressions.

The rules layer runs first on every enquiry. It is free, deterministic and
good at the fields that have a fixed shape (phones, emails, quantities).
The LLM layer then fills in what rules cannot read reliably, such as the
customer category or a one-line summary.
"""

from __future__ import annotations

import re

from .schema import Category, Lead, Product, Urgency

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# UAE mobiles and landlines in the common written forms:
# +971 50 123 4567, 00971501234567, 050-123-4567, 04 123 4567
PHONE_RE = re.compile(
    r"(?<!\d)(?:(?:\+|00)971[\s-]?|0)(?:5[024568]|[234679])[\s-]?\d{3}[\s-]?\d{4}(?!\d)"
)

COMPANY_RE = re.compile(
    r"\b((?:[A-Z][\w&'.-]*\s){0,5}[A-Z][\w&'.-]*\s"
    r"(?:L\.?L\.?C|LLC|FZE|FZCO|FZ-LLC|Trading|Contracting|Contractors|Construction|Developers|Properties|Engineering|Industries|Group|Est\.?|Establishment|Co\.?))\b"
)

QUANTITY_RE = re.compile(
    r"(?P<qty>\d{1,3}(?:,\d{3})+|\d+(?:[.,]\d+)?)\s*(?P<unit>bags?|bgs|kgs?|kilos?|ltrs?|litres?|liters?|l|sqm|m2|sq\.m|pcs|pieces?|drums?|pails?|boxes|box|rolls?|tons?|tonnes?)\b",
    re.IGNORECASE,
)

NOT_A_LEAD_PATTERNS = [
    r"\bcv\b", r"\bresume\b", r"\bvacancy\b", r"\bjob (?:opening|application)\b",
    r"\bunsubscribe\b", r"\bseo services\b", r"\bguest post\b", r"\bloan offer\b",
]

URGENT_PATTERNS = [r"\burgent(?:ly)?\b", r"\basap\b", r"\btoday\b", r"\btomorrow\b", r"\bimmediately\b"]

CATEGORY_KEYWORDS: dict[Category, list[str]] = {
    Category.CONTRACTOR: ["contracting", "contractor", "contractors", "subcontractor", "site engineer", "applicator"],
    Category.CONSULTANT: ["consultant", "consultancy", "design office", "architect"],
    Category.DEVELOPER: ["developer", "developers", "real estate", "properties"],
    Category.TRADER: ["trading", "trader", "distributor", "reseller", "hardware shop"],
    Category.END_USER: ["my villa", "my house", "my home", "my apartment", "personal use"],
}

LOCATIONS = [
    "Dubai", "Abu Dhabi", "Sharjah", "Ajman", "Ras Al Khaimah", "RAK", "Fujairah", "Umm Al Quwain",
    "Al Ain", "Jebel Ali", "Al Quoz", "Business Bay", "JVC", "Dubai Marina", "Mussafah", "Al Jaddaf",
]


def find_email(text: str) -> str | None:
    match = EMAIL_RE.search(text)
    return match.group(0).lower() if match else None


def find_phone(text: str) -> str | None:
    """Return the first UAE number in international format, e.g. +971501234567."""
    match = PHONE_RE.search(text)
    if not match:
        return None
    digits = re.sub(r"\D", "", match.group(0))
    if digits.startswith("00971"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "971" + digits[1:]
    return "+" + digits


def find_company(text: str) -> str | None:
    match = COMPANY_RE.search(text)
    if not match:
        return None
    name = match.group(1).strip()
    # Drop a leading greeting or verb that the capitalised-word pattern swallowed.
    name = re.sub(r"^(?:Hi|Hello|Dear|This Is|From|Regards|Thanks)\s+", "", name, flags=re.IGNORECASE)
    return name


def find_quantities(text: str) -> list[tuple[float, str]]:
    found = []
    for match in QUANTITY_RE.finditer(text):
        raw = match.group("qty")
        # "2,000" is a thousands separator; "2,5" is a decimal comma.
        raw = raw.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw) else raw.replace(",", ".")
        qty = float(raw)
        found.append((qty, match.group("unit")))
    return found


def find_category(text: str) -> Category:
    lowered = text.lower()
    for category, words in CATEGORY_KEYWORDS.items():
        if any(word in lowered for word in words):
            return category
    return Category.UNKNOWN


def find_location(text: str) -> str | None:
    for place in LOCATIONS:
        if re.search(rf"\b{re.escape(place)}\b", text, re.IGNORECASE):
            return place
    return None


def looks_like_lead(text: str) -> bool:
    lowered = text.lower()
    if any(re.search(p, lowered) for p in NOT_A_LEAD_PATTERNS):
        return False
    asks = ["price", "quote", "quotation", "rate", "available", "availability", "need", "require",
            "looking for", "interested", "supply", "order", "how much", "stock"]
    return any(word in lowered for word in asks) or bool(find_quantities(text))


def extract(text: str, catalogue: list[str] | None = None) -> Lead:
    """Extract a lead using rules only. Works with no network and no API key."""
    is_lead = looks_like_lead(text)
    products: list[Product] = []
    quantities = find_quantities(text)

    for name in catalogue or []:
        if re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE):
            products.append(Product(name=name))

    # Attach quantities to products in reading order; extra quantities stay unnamed.
    for index, (qty, unit) in enumerate(quantities):
        if index < len(products):
            products[index].quantity = qty
            products[index].unit = unit
        elif not products:
            products.append(Product(name="unspecified", quantity=qty, unit=unit))

    urgent = any(re.search(p, text, re.IGNORECASE) for p in URGENT_PATTERNS)
    fields_found = sum(bool(v) for v in (find_company(text), find_phone(text) or find_email(text), products))

    lead = Lead(
        is_lead=is_lead,
        company=find_company(text),
        phone=find_phone(text),
        email=find_email(text),
        products=products,
        category=find_category(text),
        urgency=Urgency.HIGH if urgent else Urgency.NORMAL,
        location=find_location(text),
        summary=text.strip().splitlines()[0][:120] if text.strip() else "",
        confidence=round(0.3 + 0.2 * fields_found, 2) if is_lead else 0.6,
    )
    return lead.fill_missing()
