# QuanTrip AI

Trip planner for 18 cities: 15 in India, plus Paris, London and New York. The repository holds two separate apps that share one set of data files.

| App | Entry point | What it does | Needs API keys |
|---|---|---|---|
| LangGraph backend | `app1.py` | Chat or JSON request in, recommended places, rough budget and a day-by-day itinerary out. Plain Python rules over the data files, no LLM. | No |
| Retrieval chatbot UI | `app.py` | Web page that retrieves 5 records for the requested city from a Chroma index (MiniLM embeddings) and asks Gemini to write an itinerary as JSON. | `GEMINI_API_KEY` |

Only the LangGraph backend has tests. The retrieval UI was not run or tested in the 2026-12 review because it needs a model download and a Gemini key.

## Run the LangGraph backend

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app1:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API docs. `python terminal_chat.py` is a command-line chat client for the same server.

| Route | Purpose |
|---|---|
| `POST /plan-trip` | Structured request, full result |
| `POST /chatbot` | Free-text message with a `session_id`, keeps the trip details between messages |
| `GET /destinations` | Cities the data covers |
| `GET /debug-data`, `GET /debug-destinations` | Raw records. Off unless `QUANTRIP_DEBUG=1`. |

Set `QUANTRIP_CORS_ORIGINS` to a comma-separated list of origins to restrict CORS. The default is `*`. Credentials are not allowed.

### Example

```bash
curl -s -X POST http://127.0.0.1:8000/plan-trip \
  -H 'content-type: application/json' \
  -d '{"destination":"Delhi","days":2,"travelers":2,"budget_type":"budget"}'
```

Abridged response:

```json
{
  "status": "success",
  "destination": "Delhi",
  "recommended_places": ["... 40 places, the first is India Gate ..."],
  "budget_breakdown": {
    "currency": "INR",
    "hotel": 2400, "food": 1600, "transport": 600, "activities": 70,
    "total": 4670, "per_person": 2335.0,
    "note": "Hotel, food and transport use fixed default rates per day. Entry prices come from the data files."
  },
  "itinerary": {
    "day_1": {
      "morning": "Visit India Gate",
      "main_place": {"name": "India Gate", "destination": "Delhi", "currency": "INR", "cost": 0}
    }
  }
}
```

### What the answers mean

- Places come only from the data files. A destination with no data, such as Tokyo, gets a message listing the cities that are covered, not a made-up plan.
- Entry prices are the numbers in the data files, in the currency named in the column, for example `entry_fee_eur_estimate`. Files with no currency in the column name are treated as rupees.
- Hotel, food and transport are fixed per-day rupee rates for three budget levels (`budget`, `mid-range`, `luxury`). They are not live prices. For Paris, London and New York no total is given, because those rupee rates do not apply there and the app has no exchange rate. Only the entry prices are summed.
- The itinerary takes one main place per day from the ranked list, which follows the interests you gave and otherwise the file order. It repeats places when there are more days than places.
- Chat destination detection is a keyword list in `app1.py` plus "to X" / "visit X". It is not a language model.

## Run the retrieval chatbot UI

```bash
python -m pip install -r requirements-rag.txt
cp .env.example .env      # then put your Gemini key in .env
uvicorn app:app --reload
```

## Data

`data/*.jsonl` holds one place per line, from several files with different column names. `travel_tools.normalize_place` maps them onto common fields (`destination`, `name`, `category`, `description`, `cost`, `currency`, `time_required`). The Banaras and Varanasi files overlap, so duplicate (destination, name) pairs are dropped when loading.

The files describe themselves as a "curated RAG knowledge base" whose hours, prices and closures can change. The repository does not record who collected them or when. Check opening hours and prices before travelling.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests run the real graph on the real data. They cover destination matching, prices and currencies, the budget, the chat replies and the app settings.

## Credits

The retrieval chatbot (`rag/`, `app.py`, the first commits) was written by pratikbandpatte. The LangGraph tools, graph and chat backend (`travel_tools.py`, `travel_graph.py`, `app1.py`, `terminal_chat.py`) are Parth's. See `git log`.
