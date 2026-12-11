# AI features

Four features use a language model. All of them work **without** one (a deterministic path answers instead), the
model never decides a number, and every call is recorded in the `llm_usage` table that backs the admin panel.

| Feature | Where | What the model does | What code does |
|---|---|---|---|
| Smart Search | search bar | turns a sentence into filters | validates them against a schema; rules parser fallback |
| Ask this property (RAG) | listing page | writes a short answer from the sources it is given | builds the sources, retrieves, checks the citations |
| Price check | listing page | explains the verdict in plain words | finds comparable listings, computes median and verdict |
| Enquiry copilot | agent console, "AI assist" | summarises the enquiry and drafts a reply | scores the lead from explicit rules |

## Ask this property (retrieval-augmented)

`POST /api/v1/properties/{id}/ask` with `{"question": "..."}`.

1. **Build sources.** The listing is cut into small chunks: overview, pricing, price history, description (two
   sentences each), amenities, location, listing info and, when there are enough comparables, a market comparison.
2. **Retrieve.** BM25 ranking over those chunks (a few dozen words each), with a small synonym table so "cost",
   "rent" and "price" meet. It runs in-process and needs no embedding API or vector database. If nothing scores
   above the threshold the answer is "I don't have that information in this listing." and no model is called.
3. **Generate.** The model gets the numbered sources and must cite them like `[1]`. Its answer is accepted only if it
   cites a source that exists. An answer with no valid citation is thrown away and the extractive answer (the top
   sources, quoted) is returned instead, so a model cannot add facts the listing does not contain.
4. The response lists only the sources that were cited, each with its label and text, and says whether the answer
   came from the `model` or was `extractive`.

Limits: retrieval is lexical, so a question phrased with unusual words can miss the right chunk (it then answers
"I don't have that information" rather than guessing). Switching to embeddings (pgvector is available on Neon)
would be the next step; it was left out to keep everything free and dependency-light.

## Price check

`GET /api/v1/properties/{id}/price-check`. Comparable listings share the listing type and property type, have a
size within 0.6x to 1.6x and bedrooms within one. The search widens in steps: same locality, then within 5 km, then
within 15 km, and it needs at least three. The verdict compares the price per sq ft with the median of the
comparables: at most -10% is *below market*, under +10% is *fair*, up to +25% is *above market*, more is *well above
market*. The typical range is the 25th to 75th percentile times the listing's area. The model only phrases the
explanation (`explanation_source` says which wrote it). This is a statistic over the listings on this site, not a
valuation.

## Enquiry copilot

`POST /api/v1/enquiries/{id}/copilot` (agents for their own enquiries, and admins). The **enquiry service** scores the
lead with explicit rules (asked to visit +25, move-in timeline +15, budget or financing +10, shared a phone number
+15, requested a visit slot +20, and so on; at least 65 is hot, at least 40 warm) and lists the reasons. It then asks
the property service, which hosts the model client and the usage log, for a summary and a reply draft, forwarding the
agent's token. If that call fails the score is still returned (`source: "unavailable"`). The draft is for the agent to
edit; nothing is sent automatically.

## Using a free model

The client speaks the OpenAI-compatible chat-completions format, so any provider that offers it can be used by
setting three variables: `XAI_API_KEY` (the provider's key), `XAI_BASE_URL` (for example the provider's `/v1` URL) and
`XAI_MODEL`. The variable names keep the original xAI prefix. Whether a given provider has a free tier today, and
whether its model follows the JSON output mode used by Smart Search and the copilot, is something to check with the
provider; this was only exercised against a local mock of the API, never a real provider. Leave the key empty to run
on the deterministic paths.

## Testing

* `pytest` covers the retrieval, the guardrails (ungrounded or failing model output), the verdict thresholds, access
  control and usage logging, with the model replaced by a mocked HTTP transport.
* `python scripts/smoke_test.py <base url>` runs the whole journey against a running stack or a deployment.
