# Robin 2.0 to Nexus Integration Report

Date: 2026-11-29  
Scope: Static, read-only architectural and integration analysis of `D:\Projects\Robin` for refactoring into `D:\Projects\nexus` (deployed on HP T630 thin client).  
Evidence basis: Direct source inspection of Robin and Nexus; no runtime execution, network/API/broker calls, or dependency installs were performed.

---

## 1. Executive Summary

- **What Robin is:** A personal multi-agent RAG and tool-calling assistant built on LangGraph (`StateGraph`), LangChain, Qdrant, Mem0, MongoDB, Neo4j, Ollama, Google Gemini, and FastMCP (`Robin/app.py`, `Robin/main.py`, `Robin/graph.py`).
- **Two UI/entry surfaces:** A 748-line Streamlit web UI (`Robin/app.py`) with sidebar ingestion, model switching, file/zip chat attachments, and token streaming; plus a 147-line async CLI (`Robin/main.py`).
- **Orchestration flow:** A compiled LangGraph workflow (`Robin/graph.py:36-80`) routes messages via keyword fast-paths, follow-up regex, or `qwen2.5:7b` JSON classification (`Robin/nodes.py:230-338`) into `repo_search`, `book_search`, `personal_search`, `specialist` (MCP), `chat`, or `oracle`.
- **Heavy external footprint:** Robin's `docker-compose.yml` runs MongoDB, Qdrant, and Neo4j (configured with 1 GB JVM heap + 512 MB pagecache), alongside local Ollama models (`qwen2.5:7b`, `llama3.1:8b`, `nomic-embed-text`) or Gemini Cloud (`GEMINI_KEYS` rotation).
- **HP T630 resource reality:** Running MongoDB + Neo4j + Qdrant + local 7B/8B Ollama LLMs on the HP T630 thin client (which already hosts 18 containers, Jellyfin, Komga, Nextcloud, Immich, Frigate, and Nexus) is **infeasible locally**; Gemini Cloud (or a remote Ollama host over Tailscale) and PostgreSQL/pgvector or lightweight Qdrant are required.
- **Reusable core:** LangGraph routing/query-rewriting logic, PDF surrounding-page extraction (`Robin/book_search.py`), code/book chunking (`Robin/ingest_repo.py`, `Robin/ingest_literature.py`), and NewsAPI/RSS + DuckDuckGo fetchers (`Robin/MCP_AGENT/mcp_server.py`) can be refactored into Nexus `backend/app/services/`.
- **Must drop/redesign:** Drop Streamlit UI, `nest_asyncio`, `pyttsx3` server-side TTS, MongoDB checkpointing, and unguarded `run_command`/`write_file`/`read_file` MCP shell tools.
- **Security/defect risks:** `MCP_AGENT/mcp_server.py:52-86,329-343` exposes arbitrary host filesystem read/write and `subprocess.run(..., shell=True)` without path sandboxing or Nexus confirmation/approval gates; `app.py:281-307` extracts `.zip` uploads without a total uncompressed size cap.
- **Integration path into Nexus:** Replace Streamlit with a React/Android-responsive Assistant page + SSE streaming endpoint (`/api/v1/assistant/...`), store chat threads/messages and encrypted AI provider keys in PostgreSQL (`007_robin_assistant` migration), and gate any host/file actions behind Nexus's existing homelab approval model.
- **Test coverage gap:** Robin has only 4 small offline `unittest` files (`Robin/tests/`) using mocks; there are no integration tests for streaming, cancellation, Gemini key rotation, Mem0, or end-to-end RAG.
- **Licensing:** No `LICENSE` file exists in `D:\Projects\Robin`; `requirements.txt` includes `torch`, `transformers`, `sentence-transformers`, and Windows-only `pywin32`/`pypiwin32` that should not be blindly ported into Nexus's Linux backend image.

---

## 2. Robin Architecture, Modules & Data Flow

### Implemented Features vs. Stubs/Legacy Artifacts
- **Implemented (verified in source):**
  - **Streamlit Web Chat (`Robin/app.py:1-748`):** Model selector (Gemini Cloud vs. Local Ollama), live pipeline step status badges (`NODE_LABELS` at `app.py:51-60`), token streaming via `robin_app.astream(..., stream_mode="messages")` (`app.py:449-491`), stop button via `threading.Event` (`app.py:221,452-454,674-676`), single-file upload (PDF/code/text, capped at 15,000 chars at `app.py:252`), `.zip` folder upload (ignoring `.git`/`node_modules`/etc. and files >200 KB at `app.py:281-307`), and sidebar vault ingestion (GitHub repos, PDF/TXT books, personal notes).
  - **Async CLI (`Robin/main.py:1-147`):** Interactive terminal loop with model choice (`1` local / `2` Gemini) and streaming output (`main.py:104-123`).
  - **LangGraph Workflow (`Robin/graph.py:36-80`):**
    - `START -> router`
    - `router -> {query_rewriter -> (repo_search | book_search), personal_search, specialist, chat, oracle}`
    - `repo_search | book_search | personal_search | specialist -> oracle -> END`
    - `chat -> END`
  - **Routing (`Robin/nodes.py:230-338`):** Attachment check (`file_context`/`folder_context` -> `chat`), `_force_route` keyword/short-message fast-path, `_is_pure_followup` regex, and `router_llm` (`qwen2.5:7b`) JSON classification fallback.
  - **RAG & Literature (`Robin/nodes.py:345-383`, `Robin/book_search.py:18-163`):** Query rewriting via `rewrite_llm`, Qdrant vector search (`repo_vault` `k=4` with 50-entry in-memory dict cache at `nodes.py:126-139`; `book_vault` `k=6`), plus PyMuPDF (`fitz`) extraction of surrounding PDF pages (`p-1, p, p+1`) from `books/` (`book_search.py:39-65`).
  - **Memory (`Robin/memory_engine.py:1-71`, `Robin/nodes.py:34-73,390-398`):** Lazy Mem0 client backed by Qdrant + Ollama + Neo4j; `oracle` queues non-blocking background saves via a daemon thread (`_memory_worker`, capped at 100 queued items, disabled if `DISABLE_MEMORY_SAVES=true`).
  - **MCP Tooling (`Robin/mcp_bridge.py:1-250`, `Robin/MCP_AGENT/mcp_server.py:1-352`):** Spawns `MCP_AGENT/mcp_server.py` over stdio per `call_mcp_agent()` call. Uses `_hard_rule_match()` (`mcp_bridge.py:108-152`) or `qwen2.5:7b` JSON multi-step planner with `{step_N_output}` substitution (`mcp_bridge.py:173-218`). Tools: `list_directory`, `read_file`, `write_file`, `web_search` (`ddgs`), `get_latest_news` / `search_news` (NewsAPI + RSS fallback via `feedparser`), `speak` (`pyttsx3`), and `run_command` (`subprocess.run(..., shell=True, timeout=20)`).
  - **Note on `ingest_personal_files.py`:** Contrary to `Robin/agent.md:61`, `Robin/ingest_personal_files.py:1-64` exists and is tested in `Robin/tests/test_ingestion.py:24-38`.
- **Legacy / Duplicate / Prototype Artifacts (do not port):**
  - `Robin/test.py` (28 KB): Older duplicate of `app.py`, not a test file.
  - Root `Robin/mcp_server.py` and `Robin/mcp_client.py`: Legacy snippets superseded by `MCP_AGENT/mcp_server.py` and `mcp_bridge.py`.
  - `Robin/arc/`, `Robin/v5/`, `Robin/tools/rss_tool.py`, `Robin/robin.py`, `Robin/pp.py`, `Robin/project/`, and empty `summery*`/`examples` files: Older prototypes/scratch artifacts.
  - `Robin/fix_db.py`: Destructive helper that deletes `REPO_COLLECTION` and `MEM_COLLECTION` in Qdrant.

### Dependencies
- `Robin/requirements.txt` (195 pinned packages) mixes core orchestration (`langgraph==1.0.8`, `langchain==1.2.9`, `langchain-google-genai==4.2.0`, `langchain-ollama==1.0.1`, `langchain-qdrant==1.1.0`, `mem0ai==1.0.3`, `mcp==1.26.0`, `qdrant-client==1.16.2`, `pymongo==4.15.5`, `neo4j==6.1.0`, `streamlit==1.54.0`) with heavy ML/OS packages (`torch==2.10.0`, `transformers==5.1.0`, `sentence-transformers==5.2.2`, `scipy==1.17.0`, `scikit-learn==1.8.0`, `pywin32==311`, `pypiwin32==223`).
- `PyMuPDF` (`fitz`) is imported in `book_search.py:19` and `app.py:256` but omitted from `requirements.txt`.

---

## 3. Persistence, External Services, Config & HP T630 Constraints

### Persistent Data & Storage Formats (Source Evidence)
- **MongoDB (`MONGO_URI`):** LangGraph conversation checkpoints via `MongoDBSaver` (`graph.py:23-33`), falling back to ephemeral `MemorySaver` if unreachable or `ROBIN_IN_MEMORY_CHECKPOINT=true`.
- **Qdrant (`QDRANT_URL`):** Three 768-dim cosine vector collections (`database.py:38-83`, `config.py:46-48,79`): `REPO_COLLECTION` (`robin_knowledge`), `BOOK_COLLECTION` (`robin_literature`), `MEM_COLLECTION` (`robin_memories`).
- **Neo4j (`NEO4J_URL`):** Graph memory store configured inside Mem0 (`config.py:100-107`, `docker-compose.yml:29-42`).
- **Local Filesystem:** `repos/` (cloned Git repos via `GitPython` / `git`), `data/literature/` and `books/` (duplicated PDF/TXT files for `fitz` page lookup in `ingest_literature.py:66-93` and `app.py:368-385`), `personal_data/` (uploaded personal notes in `ingest_personal_files.py:16,36-37`).

### External APIs, Services & Models (Source Evidence)
- **Ollama (`OLLAMA_BASE_URL`):** Used eagerly/implicitly by `router_llm` (`qwen2.5:7b`), `rewrite_llm` (`qwen2.5:7b`), `local_oracle_llm` (`llama3.1:8b`), `mcp_bridge._planner_llm` (`qwen2.5:7b`), `OllamaEmbeddings` (`nomic-embed-text`), and Mem0 (`MEMORY_LLM_MODEL` + `EMBED_MODEL`).
- **Google Gemini (`GEMINI_KEYS`, `GEMINI_MODEL`):** Pre-warms one `ChatGoogleGenerativeAI` client per comma-separated key at `nodes.py:99-113`, rotating on exception (`nodes.py:158-167,418-431`).
- **Web/News:** DuckDuckGo (`ddgs` in `MCP_AGENT/mcp_server.py:101-126`), NewsAPI (`NEWS_API_KEY` in `mcp_server.py:15,174-206,256-305`), RSS feeds via `feedparser` (`mcp_server.py:164-171,209-223`), and article scraping via `newspaper3k` / `BeautifulSoup` (`mcp_server.py:28-45`).

### Configuration Variable Names (No Secret Values)
From `Robin/config.py`, `Robin/.env.example`, `Robin/nodes.py`, `Robin/book_search.py`, `Robin/graph.py`, `Robin/main.py`, `Robin/MCP_AGENT/mcp_server.py`:
- Identity/Persona: `USER_ID`, `USER_NAME`, `USER_COLLEGE`, `USER_GRAD_YEAR`, `USER_INTERESTS`, `USER_VISION`, `USER_STACK`, `ROBIN_NAME`, `ROBIN_ROLE`, `ROBIN_PERSONALITY`, `ROBIN_MENTOR_AREAS`, `APP_VERSION`, `GPU_NAME`.
- API Keys: `GEMINI_KEYS`, `NEWS_API_KEY`.
- Infrastructure/Collections: `QDRANT_URL`, `OLLAMA_BASE_URL`, `MONGO_URI`, `REPO_COLLECTION`, `BOOK_COLLECTION`, `MEM_COLLECTION`, `NEO4J_URL`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`, `BOOKS_COPY_DIR`.
- Models & Flags: `ROUTER_MODEL`, `REWRITE_MODEL`, `LOCAL_ORACLE_MODEL`, `GEMINI_MODEL`, `EMBED_MODEL`, `MEMORY_LLM_MODEL`, `DISABLE_MEMORY_SAVES`, `ROBIN_IN_MEMORY_CHECKPOINT`.

### HP T630 Thin Client Resource Considerations
- **Observed Nexus baseline (`docs/HANDOFF.md:30`):** HP T630 already runs 18 containers, 6 Compose projects, 216 services, Jellyfin, Komga, Nextcloud, Immich, Frigate, and Nexus (`postgres:16-alpine`, FastAPI backend, Nginx frontend).
- **Inference (not measured at runtime):**
  - Robin's `docker-compose.yml:37-40` allocates `512M` pagecache + `512M–1G` heap to Neo4j alone, plus MongoDB and Qdrant. Adding MongoDB + Neo4j + local 7B/8B Ollama inference on the HP T630 would likely exhaust RAM/CPU and starve existing media/homelab services.
  - **Recommended footprint:** Do **not** deploy MongoDB or Neo4j to the HP T630. Store chat threads/checkpoints and structured memory/notes in Nexus's existing PostgreSQL 16; run LLM/embedding inference via Gemini Cloud or an external GPU host (e.g., Omen over Tailscale via configurable `OLLAMA_BASE_URL`); use either `pgvector` in PostgreSQL or a single lightweight Qdrant container only if vector RAG is enabled.

---

## 4. Feature-by-Feature Integration Map into Nexus

Nexus (`D:\Projects\nexus`) uses FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 (Alembic at `006_library_preferences`) + React 18 / TypeScript / TanStack Query / Capacitor Android (`backend/app/main.py`, `frontend/nginx.conf`).

| Robin Feature | Reuse After Refactoring | UI / Client Adaptation (Web + Android) | Nexus Backend / DB / Migration Needs | Drop or Redesign |
| --- | --- | --- | --- | --- |
| **Chat & Streaming (`app.py`, `nodes.py`)** | `router`, `query_rewriter`, `chat_node`, `oracle` streaming logic | New `/assistant` route in React (`Layout.tsx` + `MorePage.tsx`), SSE client (`fetch` + `ReadableStream` or `EventSource`, `nginx.conf:42` already has `proxy_buffering off`), mobile-safe composer + stop button (`AbortController`) | New `assistant.py` router (`/api/v1/assistant/threads`, `/chat` SSE), `assistant_service.py`, `007_robin_assistant` tables (`assistant_threads`, `assistant_messages`) | Drop Streamlit, `nest_asyncio`, `st.session_state`, and `MongoDBSaver` |
| **Model & Key Management (`config.py`, `nodes.py`)** | Gemini key rotation & local/cloud fallback pattern | Settings UI inside Nexus `/system/settings` or `/assistant` (never expose raw keys in responses or exports) | Store encrypted AI provider config (`GEMINI_KEYS`, `NEWS_API_KEY`, `OLLAMA_BASE_URL`) using `NEXUS_CREDENTIAL_KEY` (`security.py`) | Drop `.env` plaintext `USER_*` / `ROBIN_*` persona hardcoding; store per-user profile in DB |
| **File & `.zip` Chat Attachments (`app.py:249-307`)** | `parse_uploaded_file` (PDF via `pypdf`/`fitz`, text decode) & `.zip` safe extractor | Mobile-friendly file picker in React composer; clear attachment chip | Multipart upload endpoint with strict file count, compressed & uncompressed size caps, and path-traversal checks | Drop Streamlit dropzone CSS hacks |
| **Codebase & Book RAG (`ingest_repo.py`, `ingest_literature.py`, `book_search.py`)** | Chunking splitters, `extract_pdf_pages` (`p-1, p, p+1`), optional Komga/Nexus book bridge | Vault management tab in `/assistant` (status, re-index trigger, source citations) | Background job in `sync_scheduler` or on-demand task; store vault metadata in PostgreSQL; vectors in `pgvector` or optional Qdrant | Drop duplicate `data/literature/` + `books/` file copying; use single `storage/vault/` path |
| **Personal Memory (`memory_engine.py`, `ingest_personal_files.py`)** | Explicit memory search/save interface | Memory viewer/delete UI in `/assistant` so user owns their memories | PostgreSQL `assistant_memories` table (+ optional vector index); replace silent daemon-thread swallows with logged background tasks | Drop Neo4j + Mem0 eager multi-DB stack unless explicitly opted in |
| **MCP Tools (`mcp_bridge.py`, `MCP_AGENT/mcp_server.py`)** | `web_search`, `get_latest_news`, `search_news`, safe Nexus read tools (library/homelab queries) | Tool-call step badges in Assistant UI; confirmation modal for any mutating action | In-process Python service tools (no per-call stdio subprocess spawn); reuse Nexus `homelab_service` / `library` services | **Drop** `speak` (`pyttsx3`), unguarded `write_file`/`read_file`/`list_directory`, and arbitrary `run_command(..., shell=True)` |

---

## 5. Defects, Security/Data-Loss Risks, Conflicts & Missing Tests

### Security & Data-Loss Risks (Source Evidence)
1. **Unrestricted Host Shell & Filesystem Access (`MCP_AGENT/mcp_server.py:52-86,329-343`):** `read_file`, `write_file`, and `list_directory` resolve arbitrary paths with no root jail; `run_command` executes `subprocess.run(command, shell=True, timeout=20)` with no allowlist, confirmation, or audit log. Exposing this behind Nexus's web/Android API would bypass Nexus's homelab approval/reauthentication model (`docs/HANDOFF.md:21`).
2. **Zip Bomb / Unbounded Extraction (`app.py:281-307`):** `parse_uploaded_folder` checks per-file `member.file_size > 200_000` (`app.py:296`) but has no cap on total uncompressed bytes, member count, or memory usage.
3. **Eager/Unvalidated External & Hardcoded Targets:**
   - `ingest_personal_data.py` & `agent.md:67-69`: Note `agent.md` warns of hardcoded URLs/IDs; in current `nodes.py:79-91` and `mcp_bridge.py:52-57`, `router_llm`, `rewrite_llm`, `local_oracle_llm`, and `_planner_llm` are instantiated **at module import time**, and `nodes.py:113` pre-warms Gemini clients at import time.
   - `graph.py:28-30`: Creates a synchronous `MongoClient(..., serverSelectionTimeoutMS=2000)` on `build_graph()` call.
4. **Silent Data Loss in Background Memory (`memory_engine.py:41-71`, `nodes.py:40-51`):** `add_to_memory` swallows all `TypeError` and `Exception` silently; `_memory_queue` is an in-memory `queue.Queue(maxsize=100)` that drops oldest items when full (`nodes.py:67-72`) and loses queued saves on process restart.
5. **Silent Context Truncation:** `nodes.py:468-477` truncates uploaded file/folder contexts at `5,000` chars (local) or `14,000` chars (Gemini), and `app.py:252,265` truncates parsed files at `15,000` chars without surfacing exact dropped file lists on `.zip` uploads.

### Integration Conflicts with Nexus
- **Database & Auth:** Robin uses MongoDB + Qdrant + Neo4j with a single `USER_ID` from `.env`, whereas Nexus uses PostgreSQL 16 + SQLAlchemy 2.0 + JWT `get_current_user` + `NEXUS_CREDENTIAL_KEY`.
- **Per-Request Stdio Subprocess Overhead (`mcp_bridge.py:195-198`):** Spawning a fresh `python MCP_AGENT/mcp_server.py` stdio process on every `specialist` call adds latency and process churn inside FastAPI; tools should be native async Python services in Nexus.
- **Image/Dependency Bloat:** Importing Robin's `requirements.txt` (`torch`, `transformers`, `sentence-transformers`, `pywin32`, `streamlit`) would conflict with Nexus's lean `backend/requirements.txt` (21 packages) and break Linux Docker builds (`pywin32`).
- **Sync/Async Mixing (`nodes.py:436-451,538-555`):** `app.py` relies on `nest_asyncio.apply()` (`app.py:14`) and wraps sync `.stream()` generators in threads; FastAPI's `uvicorn` event loop prohibits `nest_asyncio` and should use native async `astream` / `httpx` clients.

### Missing Tests (Observed in `Robin/tests/`)
- `Robin/tests/` contains 4 unit test files (`test_router.py`, `test_mcp_bridge.py`, `test_config_and_prompts.py`, `test_ingestion.py`) covering `_force_route`, `_is_pure_followup`, attachment routing, `_hard_rule_match`, lazy imports, and mocked `ingest_p_files`.
- **Missing:** Tests for `oracle`/`chat_node` streaming and cancellation, Gemini key rotation and fallback to local Ollama, `query_rewriter`, `repo_search` cache behavior, `book_search` PDF page extraction with real/fixture PDFs, `.zip` upload limits, `memory_engine` persistence, and end-to-end graph execution.

---

## 6. Phased Implementation Plan & Validation Gates

### Phase 1: Core Assistant & Chat Persistence (Lowest Risk, High Value)
- **Backend:** Add Alembic migration `007_robin_assistant` (`assistant_threads`, `assistant_messages`, encrypted `assistant_provider_configs`). Implement `assistant_service.py` (native async Gemini/Ollama client with key rotation, `get_combined_prompt` using Nexus user profile, and SSE streaming endpoint `/api/v1/assistant/chat`).
- **Frontend/Android:** Add `/assistant` page (`AssistantPage.tsx`), wire into `Layout.tsx` and `MorePage.tsx`, implement SSE streaming + `AbortController` stop button, and verify mobile layout (`390px`) and Android hardware Back behavior.
- **Gate:** `pytest` unit/API tests with mocked LLM streams; `npm run build`; isolated `006 -> 007` PostgreSQL migration test.

### Phase 2: Safe Tools (Web/News + Nexus-Native Read Tools)
- **Backend:** Port `web_search` (`ddgs`), `get_latest_news`, and `search_news` (NewsAPI + RSS fallback) as in-process async tools (no stdio MCP subprocess, no shell/filesystem tools). Add read-only Nexus tools (querying user's Nexus library stats/items).
- **Gate:** Unit tests for tool routing, NewsAPI-to-RSS fallback, and timeout bounds; verify zero shell/filesystem exposure.

### Phase 3: Attachments, Literature/Repo RAG & Personal Memory
- **Backend:** Add bounded file/zip attachment parsing (strict size/count limits) and `assistant_memories` PostgreSQL table. Optionally connect to Qdrant (on external host or lightweight container) + `book_search` PDF page extraction, reusing Nexus's `storage/` volume instead of duplicating files.
- **Gate:** Memory/CPU check on HP T630 (`docker stats`), end-to-end RAG tests with mocked embeddings, and Android/web regression check.

---

## 7. Open Questions for the User (Max 3 Blocking Decisions)

1. **LLM & Embedding Compute Target:** Should Nexus's Robin integration run **Gemini Cloud-only** on the HP T630, or should it also target a remote **Ollama** host (e.g., your Omen over Tailscale) for local models/embeddings?
2. **Vector Store Scope:** Do you want **Qdrant** deployed (or connected remotely) for Codebase/Book RAG, or should Phase 1–2 ship with **PostgreSQL-only** chat + personal notes/memories + web/news tools first?
3. **Host/Repo Tools Boundary:** Should Robin's file/command tools (`read_file`, `write_file`, `run_command`) be **dropped permanently** in Nexus (leaving host control solely to Nexus's authenticated Homelab UI), or exposed only as read-only repo/vault queries?
