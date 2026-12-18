import pytest

from leadlens import rules
from leadlens.schema import Category, Urgency

CATALOGUE = ["tile adhesive", "grout", "waterproofing", "epoxy"]


@pytest.mark.parametrize("raw, expected", [
    ("+971 50 123 4567", "+971501234567"),
    ("00971501234567", "+971501234567"),
    ("050-123-4567", "+971501234567"),
    ("call me on 04 123 4567", "+97141234567"),
])
def test_phone_formats(raw, expected):
    assert rules.find_phone(raw) == expected


def test_no_phone():
    assert rules.find_phone("order 1234567 bags") is None


def test_email_lowercased():
    assert rules.find_email("Send to Omar.K@GulfStar.ae please") == "omar.k@gulfstar.ae"


def test_company_suffixes():
    assert rules.find_company("Hi, this is Omar from Gulf Star Contracting LLC") == "Gulf Star Contracting LLC"
    assert rules.find_company("Blue Line Trading needs a quote") == "Blue Line Trading"


def test_quantities_and_units():
    assert rules.find_quantities("Need 120 bags and 40 drums, also 2.5 ltrs") == [
        (120.0, "bags"), (40.0, "drums"), (2.5, "ltrs"),
    ]


def test_thousands_separator_and_decimal_comma():
    assert rules.find_quantities("2,000 sqm and 2,5 kg") == [(2000.0, "sqm"), (2.5, "kg")]


def test_full_rule_extraction():
    text = ("Hi, this is Omar from Gulf Star Contracting LLC. Need 120 bags tile adhesive "
            "and 40 drums waterproofing for a villa in JVC, urgent. Call 050 123 4567")
    lead = rules.extract(text, CATALOGUE)
    assert lead.is_lead
    assert lead.company == "Gulf Star Contracting LLC"
    assert lead.phone == "+971501234567"
    assert [(p.name, p.quantity, p.unit) for p in lead.products] == [
        ("tile adhesive", 120.0, "bags"), ("waterproofing", 40.0, "drums"),
    ]
    assert lead.category == Category.CONTRACTOR
    assert lead.urgency == Urgency.HIGH
    assert lead.location == "JVC"
    assert lead.missing == []


def test_job_application_is_not_a_lead():
    lead = rules.extract("Dear HR, please find my CV attached for the vacancy.")
    assert not lead.is_lead
    assert lead.missing == []


def test_missing_fields_are_listed():
    lead = rules.extract("Price for epoxy grout please", CATALOGUE)
    assert lead.is_lead
    assert "company" in lead.missing
    assert "phone_or_email" in lead.missing
