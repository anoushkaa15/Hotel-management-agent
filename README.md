# The Linden Concierge

A Streamlit service desk for a fictional New York hotel. Run commands from the repository root. Python 3.12 and MySQL 8.0.46 were used for development.

## Install

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

On Linux with uv, use `uv venv --python 3.12 && uv pip install --torch-backend cpu -r requirements.txt` for a CPU build, then activate the environment.

Create a database using an administrator account in MySQL.

```sql
CREATE DATABASE IF NOT EXISTS concierge CHARACTER SET utf8mb4;
```

Grant a dedicated user CREATE, REFERENCES, INDEX, SELECT, INSERT, UPDATE and DELETE on that database for setup and development. Restrict runtime access to normal data operations after initialization. Configure .env locally or inject environment variables. Keep .env private.

| Variables | Purpose |
| --- | --- |
| MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE | MySQL connection. Port defaults to 3306. MYSQL_SOCKET optionally selects a local Unix socket. |
| GEMINI_API_KEY, GEMINI_MODEL | Gemini planning and grounded writing. Pick a model available to your project. Without access the app uses local English rules and quotes the guide. |
| FOURSQUARE_API_KEY | Foursquare Places service key with search and rating field access. Live search is unavailable without it. |
| HOTEL_LATITUDE, HOTEL_LONGITUDE, HOTEL_TIMEZONE | Search center and local appointment clock. Defaults are Times Square and America/New_York. Set before seeding. |
| EMBEDDING_MODEL | Defaults to sentence-transformers/all-MiniLM-L6-v2. A trusted local Sentence Transformer directory also works. Set to offline for TF-IDF keyword matching with a small synonym list. |

## Initialize and launch

```bash
python -m database.store
python -m rag.index
streamlit run app.py
```

Initialization creates missing tables and seeds the hotel and services. It does not migrate existing tables. The first semantic indexing run downloads weights from Hugging Face. Drop text-based PDFs, Markdown or UTF-8 text files under knowledge/, rerun indexing and restart Streamlit after edits. Scanned PDFs require OCR first. Chroma stores separate persistent collections by document content and model in .chroma/. Retire old collections when replacing sensitive material. The guide tab shows the sample guide.md.

For a temporary local smoke test without MySQL or a model download, export `LOCAL_SQLITE=1 EMBEDDING_MODEL=offline` before all three commands. This writes local.db. Unset LOCAL_SQLITE to resume MySQL.

### Prepared cloud instance

The saved environment startup instructions launch a development-only MySQL server with networking disabled in a private directory. Its local root account uses no password and relies on filesystem isolation. Never expose this instance over TCP or share the runtime directory. While that server is running, a new shell can use:

```bash
cd /workspace/Hotel-management-agent
source .venv/bin/activate
export MYSQL_SOCKET=/workspace/hotel-runtime/mysql.sock MYSQL_USER=root MYSQL_DATABASE=concierge
export HF_HOME=/workspace/hotel-runtime/hf EMBEDDING_MODEL=offline
python -m database.store
python -m rag.index
# Only if Streamlit is stopped
streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

For full semantic mode, enable Hugging Face model downloads in environment settings, set EMBEDDING_MODEL to sentence-transformers/all-MiniLM-L6-v2, reindex and restart. Supply API keys through secure environment settings. Gemini receives recent conversation turns and relevant excerpts. Foursquare receives search terms and location. Review privacy requirements before using personal data.

## Try it

1. Ask “Can you tell me whether the hotel has a spa and book tomorrow at 5 PM?”
2. Provide a name, check the displayed date and service, then choose Confirm or Discard.
3. Ask “My bookings”. Copy the ID and say “Move <ID> to tomorrow at 6 PM” or “Cancel <ID>”. Confirm the new request.
4. Try “Find cafes within 2 km” with Foursquare enabled.

The supervisor builds an ordered plan. LangGraph routes through information, nearby and reservation tools, then combines their replies. An explicit user confirmation is required for writes, even when Gemini proposes a complete booking. Each service has one slot per full hour during opening hours. Availability is rechecked inside the transaction. A composite primary key prevents simultaneous reservations, and a revision check protects changes. A failed move rolls back the original slot release.

Guest identity and conversation live in Streamlit session state. Reset clears the conversation and retains the session guest. Reloading or ending a session can lose access to its history. Records remain in MySQL. Add authenticated guest accounts, data retention controls, migrations, monitoring and deployment-specific secret management before public use. Room types are informational. The app reserves service time, with no payment processing, room inventory or dispatch integration.

## Checks

```bash
python -m pytest -q
# Create a dedicated empty concierge_test database and grant the same permissions first.
TEST_MYSQL=1 LOCAL_SQLITE=0 MYSQL_DATABASE=concierge_test python -m pytest -q
# With model access
TEST_MODEL=sentence-transformers/all-MiniLM-L6-v2 python -m pytest -q -k semantic
```

Default tests use temporary SQLite databases and real Chroma with offline vectors. The MySQL option exercises transactions and concurrent requests and leaves test records. Always use a separate test database. The UI test uses its own SQLite database. HTTP tests use controlled responses. The semantic test skips unless TEST_MODEL is set.

## Files

```text
app.py                        Streamlit guest interface
config.py                     Local clock and service catalog
agents/{supervisor,booking}.py Intent planning and reservation dialog
graph/workflow.py             StateGraph, specialized tool nodes and response
database/store.py             SQLAlchemy schema, seed and transactions
integrations/{gemini,foursquare}.py  HTTPS clients
rag/index.py                  Extraction, embeddings, Chroma and grounded answers
knowledge/guide.md            Sample hotel policies and prices
tests/test_app.py             Integration, UI and error-path checks
.streamlit/config.toml        Theme and server defaults
.env.example, requirements.txt Configuration and dependencies
```
