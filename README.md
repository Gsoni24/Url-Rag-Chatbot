# Kubernetes Docs Q&A (RAG service)

A small service that answers questions **only** from a fixed set of Kubernetes documentation pages.
It scrapes the pages in `urls.txt`, stores them in ChromaDB, and answers questions through a
FastAPI endpoint, with a source link for every answer. Questions the docs do not cover are refused.

## How it works

```
urls.txt --> app/scraper.py --> ChromaDB (data/chroma)
               robots.txt, 1 request/sec, cache, duplicate + broken URL

question --> app/main.py (Streamlit) --> POST /ask (app/api.py) --> app/chains.py
                                                                   |-- ChromaDB: find the 3 most relevant chunks
                                                                   |-- Groq LLM: answer from those chunks only
                                                                   \-- {answer, refused, sources}
```

The interface (Streamlit) only calls the API. All searching and answering happens in the API.

## Project layout

| File | Job |
|---|---|
| `app/scraper.py` | Reads `urls.txt`, scrapes every page, splits it into chunks, stores them in ChromaDB |
| `app/chains.py` | `Chain` class: ChromaDB lookup + prompt + Groq model |
| `app/api.py` | FastAPI app with `POST /ask` and `GET /health` |
| `app/main.py` | Streamlit page that calls the API |
| `app/evaluate.py` | Runs labeled questions against the API and prints the scores |
| `urls.txt` | The list of pages to scrape (given by the assessment) |
| `PLAN.md` | The design and build plan |

## Setup

You need [uv](https://docs.astral.sh/uv/) and a free [Groq API key](https://console.groq.com/keys).

1. Install the dependencies (uv also installs the right Python version):
   ```
   uv sync
   ```
2. Create a file named `.env` inside the `app/` folder with your key:
   ```
   GROQ_API_KEY=your-key-here
   ```

All commands below are run from the project folder.

## Run

1. Scrape and index the pages (done once):
   ```
   uv run python app/scraper.py
   ```
   The first run downloads 11 pages and prints `failed (HTTP 404)` for the broken URL.
   It stores 152 chunks in ChromaDB. The first run also downloads the embedding model
   (about 80 MB), so it can take a minute. Later runs use the cached pages in `data/pages.json`.
   Add `--force` to download the pages again.

2. Start the API:
   ```
   uv run uvicorn api:app --app-dir app --port 8000
   ```
   Interactive docs: http://127.0.0.1:8000/docs

3. Start the interface (in a second terminal):
   ```
   uv run streamlit run app/main.py
   ```
   Then open http://localhost:8501.

4. Run the evaluation (the API must be running):
   ```
   uv run python app/evaluate.py
   ```

## API

`POST /ask` with a JSON body:

```json
{"question": "What is a ConfigMap used for?"}
```

Answered question:

```json
{"answer": "A ConfigMap stores ...", "refused": false,
 "sources": [{"url": "https://v1-33.docs.kubernetes.io/docs/concepts/configuration/configmap",
             "heading": "ConfigMaps"}]}
```

Refused question:

```json
{"answer": null, "refused": true, "sources": []}
```

| Status | When |
|---|---|
| 200 | The question was answered or refused |
| 422 | The question is missing, shorter than 3 characters or longer than 500 |
| 502 | The call to the LLM failed |
| 503 | ChromaDB is empty (run the scraper first) |

`GET /health` returns `{"status": "ok", "chunks": 152}`.

## Design choices

| Choice | Why |
|---|---|
| **ChromaDB** (local, persistent) | No server to set up, and it is on the list the assessment allows. It comes with a built-in embedding model (all-MiniLM-L6-v2), so no embedding API key is needed. |
| **One chunk per section** | Each chunk is a heading plus the text under it, so every chunk is about one topic and always knows its page and section. A code block is never split, because it is copied as one piece. |
| **Groq with `openai/gpt-oss-120b`** | Fast and free to try. Temperature is 0 so the same question gives the same answer. |
| **LangChain** (`init_chat_model`, `prompt \| llm`) | A short, readable way to build the prompt and call the model. |
| **FastAPI** | Request validation and the 422 error come automatically from one Pydantic model. |
| **BeautifulSoup + requests** | Full control over which part of the page is kept, and code blocks can be copied exactly. |
| **Streamlit** | A working interface in a few lines. |

How the scraped pages are handled:

- **Polite scraping:** `robots.txt` is checked before any page is requested, and there is a one
  second pause between requests.
- **No re-downloading:** all pages are saved to `data/pages.json` after the first run.
- **Duplicate URL:** the two `service` URLs differ only by `#fragment` and a trailing slash.
  Both are removed before comparing, so the page is scraped once.
- **Broken URL:** a page that does not return HTTP 200 is reported and skipped.
- **Clean content:** only the article (`<div class="td-content">`) is kept, without navigation,
  the version banner and the footer.
- **No duplicates when indexing again:** the old chunks of each page are deleted before the new
  ones are stored. Running the scraper twice gives the same 152 chunks.

## Evaluation results

`app/evaluate.py` runs 11 questions: 7 that the docs cover and 4 that they do not.

| Measure | Result (2026-12-12) |
|---|---|
| Retrieval accuracy (answered, expected page in the sources) | 7 / 7 |
| Refusal accuracy (out-of-scope questions refused) | 4 / 4 |
| Failures | 0 |

## Known limitations

- **Refusal relies on the prompt alone.** The model is told to reply `REFUSED` when the context
  does not answer the question. There is no similarity check before the model is called.
- **The evaluation set is small** (11 questions written during the build).
- **Sources are the 3 chunks that were retrieved**, not exactly the ones the answer used.
- **Lists and tables are stored as plain text.** Their content is kept, but not their structure.
- **A long section becomes one long chunk.**
- **Changed pages are only picked up with `--force`**, because cached pages are not downloaded again.
- **No retries.** A page that fails because of a network error is skipped like the broken URL.

## What I would improve

1. Use a larger evaluation set and also check whether the answer text is correct.
2. Let the user paste a new documentation URL. The service would scrape that page, add it to the
   database, and answer questions from it too.
3. Retry failed requests a few times with a pause between attempts.

## What broke

- **The LLM model disappeared.** The first version used `llama-3.3-70b-versatile`, which Groq no
  longer offers (HTTP 404 `model_not_found`). I listed the models available to my key and
  switched to `openai/gpt-oss-120b`.
- **The duplicate URL was scraped twice.** Removing the `#fragment` left two URLs that differed
  only by a trailing slash. The comparison now also removes that slash.

## AI tools used

- **Tool:** OpenCode, with the GLM 5.4 model.
- **Help taken:** The code for this project (`app/scraper.py`, `app/chains.py`, `app/api.py`,
  `app/main.py`, `app/evaluate.py`), this README and `PLAN.md` were written by the AI assistant.
  The structure and style are adapted from my earlier Cold Email Generator project, which I
  wrote myself and which uses the same stack (Groq, LangChain, Streamlit, ChromaDB). The `Chain`
  class with `init_chat_model` and the `prompt | llm` pattern are taken from that project and
  adapted for this one.
- **My part:** I chose the requirements and the simple structure, reviewed every file, ran and
  tested each step, and committed each file separately.
