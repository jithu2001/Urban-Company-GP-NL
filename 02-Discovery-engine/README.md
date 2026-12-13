# Urban Company — AI Discovery Engine

A Streamlit research tool for exploring public feedback about household services, Urban Company and repeat usage. It is an independent project and is not affiliated with Urban Company. Public feedback is not a representative customer cohort, and this app **does not calculate Urban Company's actual 90-day repeat booking rate**.

## Mentor quick start

1. Open the application. The default Ollama provider runs locally without an API key; cloud providers require an operator-configured server-side key.
2. Choose **Add feedback**. Upload CSV files, download a template, load the 40-review demo dataset or load the synthetic examples. Review validation errors and excluded duplicates.
3. In **Analyze feedback**, choose the number of in-scope English entries and selection method; model and batch settings are under advanced settings. Click **Analyze feedback**. The app screens additional entries until it reaches the target or runs out of feedback or attempts. InstaHelp and uncertain service-scope entries are held out. Previously saved in-scope English results count toward the target, and previously analyzed feedback outside the sample remains in the workspace. Each new screening counts as an attempt, even if the entry is held out. Errors are shown; the app never substitutes synthetic model results for failures.
4. In **Evidence library**, inspect feedback, intent, service category, booking evidence, exact quotes and links. Under **Find opportunities**, click **Discover themes**, review them, then click **Generate opportunity hypotheses**. Inspect supporting and contradicting evidence, tentative hypotheses, tailored questions and score breakdowns.
5. Under **AI quality check**, review the project Golden Set loaded by default or upload a different labeled set; evaluate independently and record human corrections. Export results and the **Evidence log**.
6. Use the sidebar delete button when finished. Upload only data you are authorized to process; cloud providers receive the masked review text.

**For mentors and reviewers:** on Add feedback, open **Try the example dataset** and click **Load demo dataset**. It loads 40 real public reviews from the collection (`data/samples/mentor_demo.csv`), chosen so that several topics recur and themes can form. It also includes one Hinglish comment, one InstaHelp review and one comment from a service professional, so you can watch each screen set an entry aside. Names of professionals are masked. Analyzing it needs a configured AI provider and uses up to about 40 of the session's analysis attempts.

For a key-free demonstration, load the three clearly synthetic example reviews on Add feedback. They are deliberately **not pre-analyzed**. Ollama must be running with the selected model installed for actual local analysis and theme discovery; no real analyzed dataset is bundled.

## Local installation

```bash
cd 02-Discovery-engine
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
ollama list
.venv/bin/streamlit run app.py
```

The default is **Ollama / `llama3.1:8b`** on `http://127.0.0.1:11434`. On the original development machine this model was already installed, so no extra model download was needed. Ollama must be running, and `ollama list` must show the selected model. The application does not automatically download models or delete existing ones. Local inference has no per-review API charge, but requires compute resources and can take time. Small/local models may be less accurate; evaluate with the Golden Set and inspect exact evidence before relying on results. Existing results from another provider are cached separately and do not transfer to the local model.

Alternatively configure `GEMINI_API_KEY`, `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` and select the corresponding provider/model under **Analyze feedback → Model and advanced settings**. Keep keys private. The app loads `02-Discovery-engine/.env` automatically if present, without overriding variables already set in the process environment. It does not read `discovery-engine/.env`. Keys are never added to prompts, downloaded CSVs, URLs or displayed in the UI. `DEFAULT_PROVIDER` and `DEFAULT_MODEL` select defaults; restart after changing `.env`. An existing browser session may need its data uploaded again after a restart.

The app supports local Ollama `/api/chat`, Gemini `generateContent`, OpenAI Chat Completions and Anthropic Messages. The local model receives a JSON schema and defaults to one review per request for reliability. To avoid silently truncating evidence in the 8K context, local prompts are conservatively limited to 6,000 UTF-8 bytes; if an entry or batch is too long the app reports an error. Local theme consolidation uses bounded groups, so semantically similar themes from different groups may require human merging. Structured response validation, a single schema retry, HTTP retry/backoff, cloud request pacing, checkpoints and cache are implemented. Failed records can be retried subject to the session limit. Provider availability depends on the installed local model or cloud model entitlement.

### Server configuration

| Variable | Default | Meaning |
|---|---:|---|
| `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | empty | Provider credentials, server-side only |
| `DEFAULT_PROVIDER`, `DEFAULT_MODEL` | `ollama`, `llama3.1:8b` | Default model selection |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server URL for local execution; only loopback and `host.docker.internal` are accepted |
| `OLLAMA_TIMEOUT_SECONDS` | 600 | Read timeout for local inference; initial model loading can be slow |
| `SESSION_ANALYSIS_LIMIT` | 30 | Maximum model review attempts per browser session, including failed batches |
| `MAX_UPLOAD_MB` | 10 | Per-file upload limit; Streamlit also has a 10 MB server limit in `.streamlit/config.toml` |
| `MAX_UPLOAD_ROWS` | 10000 | Maximum rows per upload/session |
| `REQUESTS_PER_MINUTE` | 30 | Cloud-provider per-process request ceiling shared by sessions; local Ollama is not subject to it |
| `INPUT_PRICE_PER_MILLION`, `OUTPUT_PRICE_PER_MILLION` | unset | Optional USD prices used to estimate last-run extraction cost; configure for the selected model |

Changing `MAX_UPLOAD_MB` above 10 also requires changing `server.maxUploadSize` in `.streamlit/config.toml`. These limits are safeguards, not a billing guarantee. Visitors can start new sessions; for public deployment add per-user/IP rate limits and spending caps at your reverse proxy and cloud provider, and monitor usage. Theme discovery only uses already analyzed evidence. Local requests are not counted against cloud provider request limits, but still consume CPU/GPU resources.

## CSV format

Required: `review_id`, `source`, `review_text`. IDs must be unique within a dataset. All other columns may be omitted and default to empty:

```text
review_id,source,source_url,published_date,collected_date,rating,title,review_text,context,collection_query,sampling_bucket
```

The Add feedback page shows a field-by-field guide, examples and download buttons. UTF-8/BOM and quoted multiline text are supported. Ratings must be 1–5, dates must be ISO 8601 and URLs must use HTTP(S). Aliases for Google Play, App Store and ConsumerComplaints are normalized; unrecognized platforms become `other`. A row with a duplicate ID or exact/near-duplicate text is excluded with a reason; cross-source duplicates are identified. Near-duplicate detection is conservative and imperfect. Original wording is preserved apart from redaction; identifiers, source metadata and line numbers permit tracing. Emails, common Indian phone numbers, explicit `Address:` fields and Reddit usernames are masked. No automatic redaction can guarantee de-identification: inspect your data before upload, especially free-form addresses and names. URLs or IDs containing detectable personal data are rejected.

No review is excluded merely for being short, negative or missing a rating. Before analysis, feedback is screened for English. Non-English, Hinglish and mixed-language feedback is held out; unclear language is held out for manual review. The screen uses a non-Latin-script check and a model pass for Latin-script feedback, so it can make mistakes. Original privacy-masked feedback and exclusion reasons remain available in the evidence library and excluded export. The provided files `reviews.csv` and `reddit_yekdqy_comments.csv` are supported via upload. No external folders are read automatically.

## Architecture and AI methodology

`CSV → validate/normalize → mask PII → deduplicate → English-only language screen → InstaHelp service-scope screen → respondent classification + multiple observations → exact-quote and second-pass AI checks → dynamic themes and evidence-link checks → human theme review → separate opportunity candidates`.

- `engine/ingestion.py`, `engine/storage.py`, `engine/analysis.py`: ingestion, per-session SQLite storage, caching/checkpoints and relevance/extraction.
- `engine/schemas.py`, `providers/`, `prompts/`: Pydantic validation, local and cloud LLM integrations and versioned prompts. Cache keys include source input hash, provider, model, prompt version and prompt content hash.
- `engine/evidence.py`, `engine/discovery.py`, `engine/opportunity_generation.py`, `engine/opportunities.py`: role and observation checks, dynamic themes, human review state, opportunity and exclusion exports.
- `engine/metrics.py`, `engine/evaluation.py`, `engine/report.py`: summary metrics, Golden Set evaluation and evidence log.
- `app.py`: Streamlit interface. `tests/`: mocked model tests and behavior checks.

The extraction model distinguishes respondent role and feedback intent: actual experience, enquiry, general opinion, recommendation, unrelated or unknown. A question alone is not a reported problem. Service categories require a quote and an AI meaning check; otherwise they are unknown. Possible core anchor and subsequent booking evidence are displayed separately, but public comments cannot establish cohort qualification. Feedback about InstaHelp (quick-service housekeeping), including mixed-service feedback mentioning it, is held out of analysis; an ambiguous InstaHelp collection query or model judgment is held for review. Ordinary housekeeping, cleaning and a service described as quick are not automatically treated as InstaHelp. The language and service-scope model checks are fallible. For feedback passing both screens, the model can identify multiple observations, each with a quote from the privacy-masked feedback. Screening uses the configured provider, adds model requests and can incur cloud-provider charges. Ollama remains local and needs no new model. Exact quote matching and a second model pass check each observation. A further second pass checks each theme-to-observation link. These AI checks are fallible, and a matching quote does not prove its interpretation. Professional-side and unrelated feedback are held out of customer themes; unclear roles, worker-pay references and failed checks are retained for manual review. Explicit repeat information is not required for a theme.

Themes are generated from observations, merged in bounded model-reviewed groups and checked against their quotes. Each theme shows distinct supporting feedback IDs, sources, isolated/recurring status, and contradictory evidence. Users can approve, reject or merge themes; a merge resets approval. Similar themes across model batches may still need manual merging, and human review remains essential. A research opportunity is generated separately from a theme and requires a quote-supported observed statement and title, a clearly unvalidated hypothesis, and 2–4 distinct, topic-linked research questions. Enquiries can support research gaps but not claimed customer problems. Single-entry candidates are marked isolated and require review. Driver and barrier categories are hypotheses, not proof of a repeat-booking effect. Potential actions involving discounts, coupons, memberships, pricing changes, professional earnings or management are flagged for scope review without deleting underlying evidence. Scores are sample-based heuristics, not demonstrated impact. The UI and opportunity CSV show the formula, individual dimensions, supporting counts and justification. Unknown impact scores zero rather than implying no impact.

The three exports have distinct purposes: `theme_summary.csv` includes observations and supporting/contradicting evidence; `opportunity_analysis.csv` contains linked research candidates and scope status; `excluded_feedback.csv` records upload, duplicate, language, service-scope, eligibility and theme-link exclusions with reasons. Old analysis results remain viewable but require re-analysis under the current English-only, InstaHelp, intent and booking checks. Re-run uncertain results in the analysis page's advanced settings. The total entries shown for a theme refers to eligible analyzed feedback, not all customers.

Public data is affected by self-selection, complaint and YouTube overrepresentation, correlated/duplicate posts, single-thread Reddit sampling, silent non-returners, unknown booking histories and missing demographics. Primary research and transaction-level data are required to evaluate actual repeat booking rates or causal explanations.

## Golden Set evaluation

The **AI quality check** page loads `02-Discovery-engine/golden_set_labeled.csv` by default. Use **Upload a different Golden Set** to select another labeled CSV; that selection remains active when navigating between pages in the same browser session. **Use project Golden Set instead** returns to the default without changing either file. A new session starts with the project default. If the default is absent or invalid, upload a valid set to continue. Each set includes the raw columns plus all 15 label columns and optional verification metadata. Only raw input fields reach the models. The English-only screen runs before extraction, and held-out entries are excluded from agreement. Results from a mixed-language Golden Set are not directly comparable with older, unrestricted runs. Categorical values use normalized exact matching, while `service_category` and `journey_stage` are compared as sets. Free-text fields are presented for human adjudication and do not reduce automatic agreement based merely on wording. Results show categorical/set agreement, per-class precision, recall and F1 with class counts, a categorical confusion table, unknown references, exact-quote and AI-support counts, reference-quote overlap, predictions and a human correction form. Quote overlap is not semantic accuracy: another quote could be valid. The current file does not contain respondent-role, feedback-intent, booking-qualification or observation-level semantic labels, so those accuracies cannot yet be measured; add manually annotated labels before claiming them.

The local `golden_set_labeled.csv` contains 20 rows whose `human_validation_status` currently says `verified`. That is metadata supplied by the file; independently verified authorship or annotation provenance has not been established by this application. If a reference field contains only unknown values, agreement cannot measure performance on other cases. Mark the data as development or holdout and track prompt/model versions; do not claim development results as independent validation. The UI never silently fabricates corrections or evaluation results.

## Persistence, privacy and deployment

Each Streamlit session uses a randomly named, isolated SQLite database under `storage/`; its cache and correction log are not shared with other sessions. Results survive reruns and interrupted runs within the same browser session. A lost session cannot currently be recovered in a new browser session; the old database remains on disk until operator cleanup. The sidebar deletes the current session database. SQLite files can contain privacy-masked feedback: protect the server and backups, restrict filesystem permissions, encrypt storage and adopt a retention/deletion policy. No login or role-based authentication is implemented. The app does not itself guarantee safe public handling of arbitrary personal data; apply a human privacy review before publishing outputs.

A Docker deployment is prepared:

```bash
docker compose up -d --build
curl http://127.0.0.1:8501/_stcore/health
```

Compose binds to localhost, runs as a non-root user, persists SQLite in a named volume and mounts `golden_set_labeled.csv` read-only. It points Ollama to `host.docker.internal`; Ollama must be reachable from the Docker bridge. An Ollama service listening only on host loopback may not be reachable from the container. Configure the host connection securely without exposing Ollama to the public internet, or use the native local installation above. Set `DOCKER_OLLAMA_BASE_URL` to override the container's host URL. The Golden Set file is excluded from the image, so a deployment that does not use Compose must mount it at `/app/golden_set_labeled.csv` to provide the project default. The default feedback and labels are visible to users of the application; review them for personal information before sharing the app. Deploy behind a TLS reverse proxy with WebSocket support, authentication/access controls as appropriate, request-body limits, IP/user rate limiting, monitoring and a retention policy. Configure a domain and proxy separately; this repository does not publish a site or supply those protections. Avoid public multi-tenant use of sensitive data until the deployment is independently security reviewed. Back up or delete the named volume according to your data policy. To stop: `docker compose down` (the volume remains).

## Tests

```bash
.venv/bin/python -m pytest -q
.venv/bin/streamlit run app.py --server.headless true
```

Tests mock LLM calls and cover schema validation, CSV input, privacy, duplicate detection, exact quotes, repeat safeguards, golden evaluation, scoring, session isolation, cache/resume and failures. The model is not a replacement for manually checking evidence or validating claims with transaction-level data.
