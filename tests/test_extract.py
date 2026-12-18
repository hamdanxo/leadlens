import json

from fastapi.testclient import TestClient

from leadlens.api import app
from leadlens.extract import extract_lead
from leadlens.llm import LLMConfig, LLMError, parse_reply

TEXT = ("Salam, Fatima here from Horizon Developers. We need a quotation for epoxy flooring "
        "for 2,000 sqm in Al Quoz. Email fatima@horizon-dev.ae")

GOOD_REPLY = json.dumps({
    "is_lead": True,
    "company": "Horizon Developers",
    "contact_name": "Fatima",
    "phone": None,
    "email": "fatima@horizon-dev.ae",
    "products": [{"name": "epoxy flooring", "quantity": 2000, "unit": "sqm"}],
    "category": "developer",
    "urgency": "normal",
    "location": "Al Quoz",
    "summary": "Horizon Developers wants a quote for 2,000 sqm epoxy flooring in Al Quoz",
    "confidence": 0.9,
})


class FakeModel:
    """Stands in for the LLM API so tests run offline."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, payload):
        self.calls.append(payload)
        return self.replies.pop(0)


def test_hybrid_extraction():
    model = FakeModel(GOOD_REPLY)
    lead, engine = extract_lead(TEXT, ["epoxy"], transport=model)
    assert engine == "hybrid"
    assert lead.contact_name == "Fatima"
    assert lead.category.value == "developer"
    assert lead.products[0].quantity == 2000
    assert lead.email == "fatima@horizon-dev.ae"
    assert lead.missing == []
    # Rule findings are passed to the model as a hint.
    assert "pattern matching" in model.calls[0]["messages"][-1]["content"]


def test_rules_override_model_on_exact_fields():
    wrong = json.loads(GOOD_REPLY)
    wrong["email"] = "fatima@wrong.ae"
    lead, _ = extract_lead(TEXT, transport=FakeModel(json.dumps(wrong)))
    assert lead.email == "fatima@horizon-dev.ae"


def test_self_repair_after_invalid_json():
    bad = json.loads(GOOD_REPLY)
    bad["confidence"] = 7  # out of range, fails validation
    model = FakeModel(json.dumps(bad), GOOD_REPLY)
    lead, engine = extract_lead(TEXT, transport=model)
    assert engine == "hybrid"
    assert len(model.calls) == 2
    assert "invalid" in model.calls[1]["messages"][-1]["content"]


def test_falls_back_to_rules_when_model_fails():
    def broken(payload):
        raise LLMError("timeout")

    lead, engine = extract_lead(TEXT, transport=broken)
    assert engine == "rules (llm failed)"
    assert lead.email == "fatima@horizon-dev.ae"


def test_rules_only_without_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LEADLENS_API_KEY", raising=False)
    config = LLMConfig(api_key=None, base_url="https://api.groq.com/openai/v1")
    _, engine = extract_lead(TEXT, config=config)
    assert engine == "rules"


def test_parse_reply_strips_code_fence():
    lead = parse_reply("```json\n" + GOOD_REPLY + "\n```")
    assert lead.company == "Horizon Developers"


def test_api_endpoints(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LEADLENS_API_KEY", raising=False)
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"

    response = client.post("/extract", json={"text": TEXT})
    assert response.status_code == 200
    assert response.json()["lead"]["email"] == "fatima@horizon-dev.ae"

    batch = client.post("/extract/batch", json={"texts": [TEXT, "Please find my CV attached"]})
    assert [item["lead"]["is_lead"] for item in batch.json()] == [True, False]
