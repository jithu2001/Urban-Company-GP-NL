# Urban Company — AI Discovery Engine

A Streamlit research tool for exploring public feedback about household services, Urban Company and repeat usage. It is an independent project and is not affiliated with Urban Company. Public feedback is not a representative customer cohort, and this app **does not calculate Urban Company's actual 90-day repeat booking rate**.

## Mentor quick start

1. Open the deployed application. No visitor API key is needed; the operator configures a server-side key.
2. Choose **Add feedback**. Upload CSV files, download a template or load the synthetic examples. Review validation errors and excluded duplicates.
3. In **Analyze feedback**, choose the sample size and selection method; model and batch settings are under advanced settings. Click **Analyze feedback**. Calls use the server key and are capped per session. Errors are shown; the app never substitutes synthetic model results for failures.
4. In **Evidence library**, inspect feedback, exact quotes and links. Under **Find opportunities**, click **Discover themes** and inspect supporting and contradicting evidence and scoring.
5. Under **AI quality check**, review the project Golden Set loaded by default or upload a different labeled set; evaluate independently and record human corrections. Export results and the **Evidence log**.
6. Use the sidebar delete button when finished. Upload only data you are authorized to process and share with the configured model provider.

For a key-free demonstration, load the three clearly synthetic example reviews on Add feedback. They are deliberately **not pre-analyzed**. A server key is required for actual analysis and theme discovery; no real analyzed dataset is bundled.

## Local installation

```bash
cd 02-Discovery-engine
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export GEMINI_API_KEY='your-server-side-key'
.venv/bin/streamlit run app.py
```

Alternatively configure `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` and select the appropriate provider/model in the app. Set keys only as environment variables or in `.streamlit/secrets.toml` (keep it private). `.env.example` documents options but `.env` is **not loaded automatically**. The existing `discovery-engine/.env` is not read automatically. Keys are never added to prompts, downloaded CSVs, URLs or displayed in the UI. Use model names available to your account. `DEFAULT_PROVIDER` and `DEFAULT_MODEL` select defaults.

The app supports Gemini `generateContent`, OpenAI Chat Completions and Anthropic Messages using HTTPS and JSON output. One prompt batch may contain 1–10 feedback items. Structured response validation, a single schema retry, HTTP retry/backoff, server-wide request pacing, checkpoints and cache are implemented. Failed records can be retried from the workspace subject to the session limit. Gemini was smoke-tested with a synthetic entry; access to other providers depends on your key and model entitlement.

### Server configuration

| Variable | Default | Meaning |
|---|---:|---|
| `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | empty | Provider credentials, server-side only |
| `DEFAULT_PROVIDER`, `DEFAULT_MODEL` | `gemini`, `gemini-2.5-flash` | Default model selection |
| `SESSION_ANALYSIS_LIMIT` | 50 | Maximum model review attempts per browser session, including failed batches |
| `MAX_UPLOAD_MB` | 10 | Per-file upload limit; Streamlit also has a 10 MB server limit in `.streamlit/config.toml` |
| `MAX_UPLOAD_ROWS` | 10000 | Maximum rows per upload/session |
| `REQUESTS_PER_MINUTE` | 30 | Per-process request ceiling shared by sessions |
| `INPUT_PRICE_PER_MILLION`, `OUTPUT_PRICE_PER_MILLION` | unset | Optional USD prices used to estimate last-run extraction cost; configure for the selected model |

Changing `MAX_UPLOAD_MB` above 10 also requires changing `server.maxUploadSize` in `.streamlit/config.toml`. These limits are safeguards, not a billing guarantee. Visitors can start new sessions; for public deployment add per-user/IP rate limits and spending caps at your reverse proxy and provider, and monitor usage. Theme-discovery calls have separate token usage and are subject to the shared request limit; they only use already analyzed evidence.

## CSV format

Required: `review_id`, `source`, `review_text`. IDs must be unique within a dataset. All other columns may be omitted and default to empty:

```text
review_id,source,source_url,published_date,collected_date,rating,title,review_text,context,collection_query,sampling_bucket
```

The Add feedback page shows a field-by-field guide, examples and download buttons. UTF-8/BOM and quoted multiline text are supported. Ratings must be 1–5, dates must be ISO 8601 and URLs must use HTTP(S). Aliases for Google Play, App Store and ConsumerComplaints are normalized; unrecognized platforms become `other`. A row with a duplicate ID or exact/near-duplicate text is excluded with a reason; cross-source duplicates are identified. Near-duplicate detection is conservative and imperfect. Original wording is preserved apart from redaction; identifiers, source metadata and line numbers permit tracing. Emails, common Indian phone numbers, explicit `Address:` fields and Reddit usernames are masked. No automatic redaction can guarantee de-identification: inspect your data before upload, especially free-form addresses and names. URLs or IDs containing detectable personal data are rejected.

No review is excluded merely for being short, negative or missing a rating. Language is model-labeled where identifiable. The provided files `reviews.csv` and `reddit_yekdqy_comments.csv` are supported via upload. No external folders are read automatically.

## Architecture and AI methodology

`CSV → validate/normalize → mask PII → exact/near deduplicate → relevance + structured extraction → quote validation → LLM theme discovery/consolidation → deterministic frequencies and scoring → human validation`.

- `engine/ingestion.py`, `engine/storage.py`, `engine/analysis.py`: ingestion, per-session SQLite storage, caching/checkpoints and relevance/extraction.
- `engine/schemas.py`, `providers/`, `prompts/`: Pydantic validation, three LLM integrations and versioned prompts. Cache keys include source input hash, provider, model, prompt version and prompt content hash.
- `engine/discovery.py`, `engine/metrics.py`, `engine/evaluation.py`, `engine/report.py`: theme discovery, deterministic analysis and prioritization, Golden Set evaluation and evidence log.
- `app.py`: Streamlit interface. `tests/`: mocked model tests and behavior checks.

The model assigns one or more relevance categories and structured fields including customer status, multiple service categories and journey stages, needs, repeat behavior, quotes, hypotheses and confidence. General discussions and service professionals are distinct from confirmed customer experience. Review text and titles are treated as untrusted data. Quotes must match the privacy-masked review text exactly; invalid quotes and unsupported repeat fields are flagged or downgraded. Conservative checks reject some questionable 90-day and corrective-service claims, but neither substring matching nor keyword checks can prove whether a transaction was qualifying or whether every classification is supported. A human must review interpretations and the model's evidence mapping.

Themes are discovered from quoted relevant observations in batches and consolidated by the model; model-selected IDs are restricted to inputs with verified quotes. Semantic theme assignments, root causes and impact are hypotheses, not deterministic proofs. Missing contradictory evidence is not proof that no contradiction exists. Opportunity scoring uses 25% supporting frequency among relevant analyzed entries; 20% proportion high-confidence direct evidence; 15% source diversity (number of sources divided by 3, capped at 1); 15% hypothesized user impact; 15% hypothesized customer-side addressability; 10% known metric stage. Unknown qualitative values score zero, meaning *insufficient information*, not no impact. Weights can be changed in the UI. Themes involving discounts, coupons, memberships, pricing, professional earnings or professional management are flagged out of scope and retain their supporting evidence.

Percentages use their explicitly displayed denominators and must not be extrapolated to all Urban Company customers. An equal-source mean is available alongside source-specific frequencies. Public data is affected by self-selection, complaint and YouTube overrepresentation, correlated/duplicate posts, single-thread Reddit sampling, silent non-returners, unknown booking histories and missing demographics. Primary research is required.

## Golden Set evaluation

The **AI quality check** page loads `02-Discovery-engine/golden_set_labeled.csv` by default. Use **Upload a different Golden Set** to select another labeled CSV; that selection remains active when navigating between pages in the same browser session. **Use project Golden Set instead** returns to the default without changing either file. A new session starts with the project default. If the default is absent or invalid, upload a valid set to continue. Each set includes the raw columns plus all 15 label columns and optional verification metadata. Only raw input fields reach the extraction model. Categorical values use normalized exact matching, while `service_category` and `journey_stage` are compared as sets. Free-text fields are presented for human adjudication and do not reduce automatic agreement based merely on wording. Results show categorical/set agreement by field, a categorical confusion table, unknown references, quote failures, predictions and a human correction form.

The local `golden_set_labeled.csv` contains 20 rows whose `human_validation_status` currently says `verified`. That is metadata supplied by the file; independently verified authorship or annotation provenance has not been established by this application. If a reference field contains only unknown values, agreement cannot measure performance on other cases. Mark the data as development or holdout and track prompt/model versions; do not claim development results as independent validation. The UI never silently fabricates corrections or evaluation results.

## Persistence, privacy and deployment

Each Streamlit session uses a randomly named, isolated SQLite database under `storage/`; its cache and correction log are not shared with other sessions. Results survive reruns and interrupted runs within the same browser session. A lost session cannot currently be recovered in a new browser session; the old database remains on disk until operator cleanup. The sidebar deletes the current session database. SQLite files can contain privacy-masked feedback: protect the server and backups, restrict filesystem permissions, encrypt storage and adopt a retention/deletion policy. No login or role-based authentication is implemented. The app does not itself guarantee safe public handling of arbitrary personal data; apply a human privacy review before publishing outputs.

A Docker deployment is prepared:

```bash
export GEMINI_API_KEY='your-server-side-key'
docker compose up -d --build
curl http://127.0.0.1:8501/_stcore/health
```

Compose binds to localhost, runs as a non-root user, persists SQLite in a named volume and mounts `golden_set_labeled.csv` read-only. The file is excluded from the Docker image, so a deployment that does not use Compose must mount it at `/app/golden_set_labeled.csv` to provide the project default. The default feedback and labels are visible to users of the application; review them for personal information before sharing the app. Deploy behind a TLS reverse proxy with WebSocket support, authentication/access controls as appropriate, request-body limits, IP/user rate limiting, monitoring and a retention policy. Configure a domain and proxy separately; this repository does not publish a site or supply those protections. Avoid public multi-tenant use of sensitive data until the deployment is independently security reviewed. Back up or delete the named volume according to your data policy. To stop: `docker compose down` (the volume remains).

## Tests

```bash
.venv/bin/python -m pytest -q
.venv/bin/streamlit run app.py --server.headless true
```

Tests mock LLM calls and cover schema validation, CSV input, privacy, duplicate detection, exact quotes, repeat safeguards, golden evaluation, scoring, session isolation, cache/resume and failures. The model is not a replacement for manually checking evidence or validating claims with transaction-level data.
