"""LeadLens: turn messy enquiries into clean, CRM-ready leads."""

__version__ = "0.1.0"

from .extract import extract_lead  # noqa: E402
from .schema import Category, Lead, Product, Urgency  # noqa: E402

__all__ = ["extract_lead", "Lead", "Product", "Category", "Urgency", "__version__"]
