# DeepL API Usage Logger

A reference implementation showing how to capture _per-request_ text and document translation usage data from the DeepL API and visualize it in a local dashboard. Built with Python, DuckDB, and Streamlit.

## Screenshots

<table>
  <tr>
    <td><img src="static/deepl-api-usage-logger-usage.png" alt="Usage tab"></td>
    <td><img src="static/deepl-api-usage-logger-errors.png" alt="Errors tab"></td>
    <td><img src="static/deepl-api-usage-logger-explorer.png" alt="SQL Explorer tab"></td>
  </tr>
</table>


## Quickstart

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in DEEPL_API_KEY and DEEPL_API_KEY_ALIAS in .env
python3 generate_test_data.py   # creates and populates translation_usage.duckdb
python3 -m streamlit run app.py  # open http://localhost:8501
```

To reset and regenerate from scratch:

```bash
python3 generate_test_data.py --reset
```

## Why we published it

If you're looking for custom reporting beyond our out-of-the-box capabilities ([CSV export](https://developers.deepl.com/docs/getting-started/managing-api-keys#get-api-key-level-usage), [admin analytics API](https://developers.deepl.com/api-reference/admin-api/organization-usage-analytics), [`/usage` endpoint](https://developers.deepl.com/api-reference/usage-and-quota)), you can log and analyze your usage data for maximum flexibility. 

Such a dataset makes it possible to inspect individual requests, group and filter your data based on usage of specific features, and get deeper insights on errors. 

This is a pattern that some of our users have implemented and find beneficial, and we want to share a reference with the broader DeepL API community. 

If you're looking for a reference project using DeepL's admin analytics API, you can find it [here.](https://github.com/DeepLcom/usage-analytics-demo-dashboard)

## What it does

Wraps the DeepL Python client to log the following fields for every translation request:

| Field | Source |
|---|---|
| `logged_at` | UTC timestamp at translation time |
| `logged_date` | UTC date at translation time |
| `source_lang` | Detected source language (from response; null for document translation) |
| `target_lang` | Target language (from request) |
| `billed_characters` | Characters billed by DeepL (from response; null on error) |
| `api_key_alias` | Human-readable alias for the API key (from env) |
| `request_id` | UUID per request, for deduplication |
| `reporting_tag` | Value of `X-DeepL-Reporting-Tag` request header |
| `is_success` | `true` = success, `false` = error |
| `error_code` | Exception class name (e.g. `QuotaExceededException`); null on success |
| `error_http_status` | HTTP status code of the error (e.g. `456`); null on success |
| `error_message` | Full error message; null on success |
| `translation_type` | `Text` or `Document` |
| `document_type` | `TXT`, `SRT`, `PDF`, `DOCX`, `XLSX`, `PPTX`, `XLIFF`, `HTML`, or `IMG`; null for text requests |

Data is stored in a local DuckDB file and visualised via a four-tab Streamlit dashboard.

## Dashboard tabs

**Usage**: successful requests only (`is_success = true`). Summary metrics (billed characters, request count, language pairs) plus a breakdown table groupable by any combination of date, language pair, reporting tag, API key, and translation type. Batched text translation requests produce one row per text, all sharing the same `request_id`. CSV export on the breakdown table.

**Errors**: failed requests only (`is_success = false`). Total error count plus a breakdown table groupable by date, API key, HTTP status, document type, error code, and error message. CSV export on the breakdown table.

**SQL Explorer**: run arbitrary DuckDB SQL against the `translation_usage` table directly. CSV export on query results. Queries are cancelled after `SQL_TIMEOUT_SECONDS` (default: 30s).

**About**: overview of the demo.


## Generating test data

`generate_test_data.py` sends real text and document translation requests to the DeepL API and triggers four real API errors to exercise the error logging path: an invalid API key (403), an unsupported target language, a document translation where source and target language are the same, and an unsupported file type (SVG). Test document files are created under `test_docs/`.

> [!NOTE]
> Running the test data generator makes real API calls and will accrue billable usage in your account.

### Generating data manually

If you want to generate text and/or document translation usage data without using `generate_test_data.py`, here's how to do so:

#### Text translation

```python
from translator import translate

results = translate(["Hello, world!"], target_lang="DE", reporting_tag="my-team")
```

#### Document translation

```python
from translator import translate_document

translate_document("input.docx", "output.docx", target_lang="DE", reporting_tag="my-team")
```

Supported document types: TXT, SRT, PDF, DOCX, XLSX, PPTX, XLIFF, HTML, PNG, JPG, JPEG. The document type is inferred from the input file extension and stored in the `document_type` column.

## Configuration

All configuration is via `.env`:

| Variable | Description |
|---|---|
| `DEEPL_API_KEY` | Your DeepL API key — never logged |
| `DEEPL_API_KEY_ALIAS` | Human-readable alias for the key — logged instead of the secret |
| `DEEPL_DB_PATH` | Path to the DuckDB file (default: `translation_usage.duckdb`) |
| `SQL_TIMEOUT_SECONDS` | Maximum query execution time in the SQL Explorer (default: `30`) |

## Logging is non-blocking

Log writes happen on a dedicated background thread via a bounded in-memory queue (`maxsize=5000`). Translation calls return immediately regardless of write queue state. If the queue is full, log entries are dropped rather than blocking the caller. Degraded logging, never degraded translation. Errors are logged on the same queue using the same drop-rather-than-block policy.

## API key alias — one instance per key

`DEEPL_API_KEY_ALIAS` is a deploy-time environment variable, so each running instance of the wrapper carries a single fixed alias. If you have multiple services making DeepL API calls and want to log them all to the same table with distinct key identifiers, run one instance of the wrapper per service, each with its own `.env` setting a different `DEEPL_API_KEY_ALIAS`. The alias is set at deploy time rather than per call, which keeps the logging layer simple and avoids leaking credential material into application code.

## Adapting for production

This is a reference pattern, not a production-ready drop-in. The design choices below are deliberate; each has a real-world counterpart worth considering before going to production.

**Storage**

- DuckDB is an embedded analytics engine. It holds up well for moderate analytical workloads, but it is a single file: no replication, no horizontal scaling, no built-in backup. For production, replace DuckDB with a managed OLAP store (ClickHouse, BigQuery, Redshift) or even Postgres if query volumes are modest.
- Storage will grow unboundedly without a retention or partitioning strategy. Plan for time-based partitioning or a periodic archiving job before data volumes become painful.
- In a containerized or ephemeral environment (Docker without a persistent volume, Kubernetes, serverless), the DuckDB file will be lost when the container stops. Mount a persistent volume or move to an external store.

**Write throughput**

- A single background thread handles all writes sequentially. At low-to-moderate request rates this is fine; at very high volumes (millions of requests/day from many concurrent callers) the worker can fall behind, the queue fills, and entries are silently dropped. The current design prioritizes translation latency over logging completeness. Make sure that tradeoff is acceptable, and consider monitoring queue depth in production.
- For higher throughput, use a real message queue (Kafka, Pub/Sub, SQS) as the buffer between the translation wrapper and the persistence layer.

**Durability**

- The in-memory queue is lost on process crash or restart. There is no write-ahead log, no retry, and no dead-letter queue. If your requirements demand complete logs, the queue must be durable (persisted to disk or an external broker) before writes land in the database.
- There is no deduplication beyond the `request_id` field. If the upstream caller retries a translation request after a transient failure, both the original and retry will be logged as separate rows. Build a deduplication step in your ingestion pipeline if this sort of double-counting is a concern.

**Schema**

- There is no migration tooling. If you need to add a column or change a type, you will need to manage the DuckDB file manually (or drop and recreate it). For production, use a proper migration framework from the start.

**Dashboard**

- Streamlit has no built-in authentication. Anyone who can reach the port can query your usage data and run arbitrary SQL via the SQL Explorer tab. The SQL Explorer is intentionally open as part of the demo, and it's probably not suitable for production without an auth proxy (OAuth, SSO, or at minimum HTTP basic auth) in front of it.
- Each Streamlit session opens its own read-only DuckDB connection, so concurrent users do not block each other. At very high concurrency, consider a different BI tool (Metabase, Grafana, Superset) pointed at the production store instead.

**Configuration and secrets**

- `.env` files are convenient locally but are not appropriate for production secret management. Use your platform's secret store (e.g. AWS Secrets Manager, GCP Secret Manager, Kubernetes Secrets, Vault) and inject values as environment variables at runtime. Never commit `.env` to version control.

**Observability**

- The logging layer has no instrumentation of its own. There is no way to tell from the outside how many entries have been dropped, how deep the queue is, or whether the worker thread has silently died. For production, expose metrics (queue depth, drop count, write latency, worker health) to your observability platform.

## Disclaimer

> [!IMPORTANT]
> This project is a sample reference implementation and is provided as-is without warranties or guarantees. You are responsible for ensuring its use complies with your data handling, privacy, and security requirements.
