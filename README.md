# structured-output-guard

**Zero-Dependency JSON Schema Validator, Deterministic JSON Auto-Repair, & Bounded Retry Engine for Guaranteed Typed LLM Outputs.**

Built by [Datamatix.pro](https://datamatix.pro) — Forward-Deployed AI Engineering for production agentic systems.

---

## Why `structured-output-guard`?

Even frontier LLMs occasionally wrap JSON in markdown fences, add conversational prose, emit trailing commas, use single quotes or Python `True`/`None`, or truncate closing braces at `max_tokens`.

`structured-output-guard` turns noisy LLM completions into **guaranteed schema-valid JSON** using **pure Python 3.10+ stdlib** (zero runtime dependencies):

- **Deterministic JSON auto-repair:** Strips markdown code fences, extracts JSON spans from prose, strips `//` and `/* */` comments, converts single-quoted keys/strings, normalizes `True`/`False`/`None`/`undefined`, strips trailing commas, and closes truncated delimiters.
- **Pure-stdlib JSON Schema validator:** Validates `type`, `required`, `properties`, `items`, `enum`, `const`, `minimum`/`maximum`, `minLength`/`maxLength`, `pattern`, `minItems`/`maxItems`, `additionalProperties`, and nested objects/arrays — emitting crisp machine-readable repair hints.
- **Bounded retry loop:** Wraps any LLM callable, feeding exact failing JSON paths and hints back on retry until valid or `max_retries` is reached.

## Architecture

```mermaid
flowchart LR
    P[Prompt + JSON Schema] --> LLM[Any LLM Callable]
    LLM --> REP[Deterministic JSON Auto-Repair<br/>Fences · Prose · Quotes · Commas · Truncation]
    REP --> VAL{Pure-Stdlib<br/>JSON Schema Validator}
    VAL -->|Valid| OK[Guaranteed Typed Output]
    VAL -->|Errors & Retries Left| HINT[Build Crisp Path-Level<br/>Repair Feedback Prompt]
    HINT --> LLM
    VAL -->|Retries Exhausted| ERR[StructuredOutputError]
```

## Quickstart

```bash
pip install -e ".[dev]"
pytest -v
python examples/guard_demo.py
```

### Python API

```python
from structured_output_guard import StructuredOutputGuard

schema = {
    "type": "object",
    "required": ["invoice_id", "total_usd"],
    "properties": {
        "invoice_id": {"type": "string", "pattern": "^INV-[0-9]{4,}$"},
        "total_usd": {"type": "number", "minimum": 0},
    },
}

guard = StructuredOutputGuard(schema, max_retries=2)
result = guard.run("Extract invoice fields as JSON.", my_llm_callable)
print(result.data, result.attempts, result.repair_actions)
```

## CLI Usage & Real Output

### Deterministically repair malformed LLM output

```bash
output-guard repair examples/broken_output.txt
```

```text
structured-output-guard :: Auto-Repair Succeeded
====================================================
Repair actions : ['stripped_markdown_fence', 'normalized_single_quotes', 'normalized_unquoted_literals', 'removed_trailing_commas', 'closed_truncated_delimiters']
{
  "invoice_id": "INV-9021",
  "currency": "USD",
  "total_usd": 1450.5,
  "approved": true,
  "line_items": [
    {
      "sku": "DMX-01",
      "qty": 2
    }
  ]
}
```

### Repair & validate against a JSON Schema

```bash
output-guard validate --schema examples/sample_schema.json --data examples/broken_output.txt --repair
```

```text
VALID :: Data conforms 100% to JSON Schema.
```

## License

Apache-2.0 — see [LICENSE](LICENSE).

---

Maintained by **[Datamatix.pro](https://datamatix.pro)** — Production Agentic AI Engineering & Affiliated Infrastructure.

---

## Enterprise, Pro Packs & Forward-Deployed Engineering

**Start free. Deploy with an engineering partner.** The single-node `structured-output-guard` engine is open source under the [Apache License 2.0](LICENSE), and you can use, modify, and self-host it under those terms.

When your team needs to connect validated model outputs to production business workflows, **[Datamatix.pro](https://datamatix.pro/)** offers commercial Pro Packs, ready-to-deploy governed agent kits, and **14-day Forward-Deployed Engineering sprints** that take a scoped workflow from discovery to production.

- **Enterprise Agent Infrastructure:** [Discuss a Pro Pack or enterprise deployment](mailto:info@datamatix.pro?subject=structured-output-guard%20-%20Enterprise%20inquiry).
- **Related DMX Pack:** [Finance Ops & Invoice-to-ERP Agent Pack](https://datamatix.pro/product/invoice-to-erp-agent-pack/).
- **Explore the stack:** [All nine Datamatix.pro open-core engines](https://github.com/datamatixpro/datamatixpro).
- **Talk to engineering:** [info@datamatix.pro](mailto:info@datamatix.pro) · [datamatix.pro](https://datamatix.pro/)
