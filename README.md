# LeadLens

**Turn messy WhatsApp and email enquiries into clean, CRM-ready leads.**

Sales teams get enquiries like *"Hi need 120 bags tile adhesive for villa in JVC urgent call 050 123 4567"* and type them into the CRM by hand. LeadLens reads the message and returns structured, validated JSON: company, contact, phone, products with quantities and units, customer type, urgency, location, and a list of what is still missing before the lead can go to a salesman.

It is the open-source core of the lead pipeline I built for a building materials distributor in Dubai, which has pushed 1,050+ leads into Zoho CRM.

## How it works

```mermaid
flowchart LR
    A[Enquiry text] --> B[Rules layer<br/>regex: phones, emails,<br/>quantities, companies]
    B -->|fields found| C[LLM layer<br/>Groq / OpenAI / Ollama<br/>JSON mode]
    C --> D{Pydantic<br/>validation}
    D -->|invalid| E[Self-repair:<br/>error sent back<br/>to the model]
    E --> C
    D -->|valid| F[Merge<br/>rules win on exact fields]
    B -->|no API key or LLM down| G[Rules-only result]
    F --> H[Lead JSON + missing fields]
    G --> H
```

- **Hybrid extraction.** Regex handles fields with a fixed shape (UAE phone formats, emails, `2,000 sqm`, `120 bags`) for free and with no network. The LLM handles what regex can't: who the customer is, intent, a one-line summary.
- **Schema-validated output.** Every answer is checked against a Pydantic model. If the model returns bad JSON or out-of-range values, the validation error is fed back and it retries.
- **Rules win on exact fields.** A model can mistype a phone number; regex can't. Exact fields from the rules layer always override the model.
- **Graceful fallback.** No API key, a timeout or an outage drops back to the rules engine, so the pipeline never stops.
- **Provider-agnostic.** Any OpenAI-compatible API: Groq (free tier, default), OpenAI, or a local model through Ollama.

## Quick start

```bash
git clone https://github.com/hamdanxo/leadlens.git
cd leadlens
pip install -e ".[dev]"

# Works immediately with the rules engine
leadlens "Hi, this is Omar from Gulf Star Contracting LLC. Need 120 bags tile adhesive and 40 drums waterproofing for a villa in JVC, urgent. Call 050 123 4567"

# Add a free Groq key to switch on the LLM layer
export GROQ_API_KEY=your_key
leadlens -f examples/enquiries.txt
```

Output:

```json
{
  "engine": "rules",
  "is_lead": true,
  "company": "Gulf Star Contracting LLC",
  "phone": "+971501234567",
  "products": [
    { "name": "tile adhesive", "quantity": 120.0, "unit": "bags" },
    { "name": "waterproofing", "quantity": 40.0, "unit": "drums" }
  ],
  "category": "contractor",
  "urgency": "high",
  "location": "JVC",
  "confidence": 0.9,
  "missing": []
}
```

## REST API

```bash
leadlens serve            # http://localhost:8000/docs for the interactive docs
```

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/health` | Status, version and whether the LLM layer is on |
| `POST` | `/extract` | `{"text": "..."}` returns one lead and the engine used |
| `POST` | `/extract/batch` | `{"texts": [...]}` up to 100 messages, processed in parallel |

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` or `LEADLENS_API_KEY` | none | Turns on the LLM layer |
| `LEADLENS_BASE_URL` | `https://api.groq.com/openai/v1` | Any OpenAI-compatible endpoint, e.g. `http://localhost:11434/v1` for Ollama |
| `LEADLENS_MODEL` | `llama-3.3-70b-versatile` | Model name for that provider |
| `LEADLENS_CATALOGUE` | building materials list | Comma-separated product names to match |

## Tests

```bash
pytest
```

19 tests cover phone and quantity parsing, the hybrid merge, self-repair after invalid JSON, fallback when the model fails, and the API endpoints. The LLM is replaced by a fake in tests, so they run offline in under a second.

## Project layout

```
leadlens/
  schema.py    Pydantic models: Lead, Product, Category, Urgency
  rules.py     Offline regex extraction
  llm.py       OpenAI-compatible client, JSON mode, self-repair loop
  extract.py   Hybrid pipeline and merge logic
  api.py       FastAPI app
  cli.py       Command line
tests/         pytest suite
examples/      Sample enquiries (made up, no real customer data)
```

## License

MIT
