"""Data models for a structured sales lead."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Category(str, Enum):
    """The kind of customer sending the enquiry."""

    CONTRACTOR = "contractor"
    CONSULTANT = "consultant"
    DEVELOPER = "developer"
    TRADER = "trader"
    END_USER = "end_user"
    UNKNOWN = "unknown"


class Urgency(str, Enum):
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class Product(BaseModel):
    """One product the customer asked about."""

    name: str = Field(min_length=1, description="Product or product family, as the customer wrote it")
    quantity: float | None = Field(default=None, ge=0, description="Amount requested, if given")
    unit: str | None = Field(default=None, description="Unit for the quantity, e.g. bags, kg, litres, sqm")

    @field_validator("unit")
    @classmethod
    def normalise_unit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        aliases = {
            "bag": "bags", "bgs": "bags",
            "kgs": "kg", "kilo": "kg", "kilos": "kg",
            "ltr": "litres", "ltrs": "litres", "l": "litres", "liter": "litres", "liters": "litres", "litre": "litres",
            "sqm": "sqm", "m2": "sqm", "sq.m": "sqm",
            "pc": "pcs", "piece": "pcs", "pieces": "pcs",
            "drum": "drums", "pail": "pails", "box": "boxes", "roll": "rolls",
        }
        cleaned = value.strip().lower()
        return aliases.get(cleaned, cleaned)


class Lead(BaseModel):
    """A sales lead extracted from a free-text enquiry."""

    is_lead: bool = Field(description="False for spam, greetings with no request, job applications, etc.")
    company: str | None = None
    contact_name: str | None = None
    phone: str | None = None
    email: str | None = None
    products: list[Product] = Field(default_factory=list)
    category: Category = Category.UNKNOWN
    urgency: Urgency = Urgency.NORMAL
    location: str | None = Field(default=None, description="Site or city mentioned in the enquiry")
    summary: str = Field(default="", description="One line a salesman can read at a glance")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    missing: list[str] = Field(default_factory=list, description="Fields a human should fill before sending to CRM")

    def fill_missing(self) -> "Lead":
        """Recompute which fields a reviewer still needs to fill."""
        required = {
            "company": self.company,
            "phone_or_email": self.phone or self.email,
            "products": self.products,
        }
        self.missing = [name for name, value in required.items() if not value] if self.is_lead else []
        return self
