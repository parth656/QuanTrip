# QuanTrip AI architecture

## LangGraph backend

`app1.py` (FastAPI) calls `travel_graph.run_trip_workflow`, which runs this graph. Every node is plain Python in `travel_tools.py`.

```text
START -> orchestrator --(destination missing)--> ask_missing_value -> END
              |
              v
         rag_search -> recommend_places --(no places, or days/travelers/budget_type missing)--> partial_response -> END
                              |
                              v
                       estimate_budget -> generate_itinerary -> group_plan -> final_response -> END
```

| Node | What it does |
|---|---|
| `orchestrator` | Lists the missing fields. Only a missing destination stops the run. |
| `ask_missing_value` | Returns the questions for the missing fields. |
| `rag_search` | Loads every record from `data/*.jsonl` and keeps those whose `destination` field matches the requested city. There are no embeddings here, despite the name. |
| `recommend_places` | Scores the places by the user's interests and sorts them. |
| `partial_response` | Returns the places found, or the list of covered cities when there are none. |
| `estimate_budget` | Sums entry prices from the data. For rupee destinations it adds fixed per-day hotel, food and transport rates. |
| `generate_itinerary` | One main place per day, in order. |
| `group_plan` | Counts interests across the `members` list. |
| `final_response` | Collects the result. |

### Destination matching

`travel_tools.destination_matches` compares the request with the place's `destination` field only, as whole words, after mapping a few spellings (`banaras`, `benares`, `bangalore`, `bombay`, `puducherry`, `nyc`). It used to search the whole record text, so a Paris request returned London and New York places whose descriptions mention Paris.

### Prices and currency

`normalize_place` reads the currency from the price column name (`entry_fee_eur_estimate` is EUR). Text columns such as `cost_category` are never used as a price. `estimate_budget` returns `total: null` for non-rupee destinations.

### Chat state

`POST /chatbot` extracts the destination, days, travelers, interests and budget type from each message with keyword rules, merges them into the session, and runs the graph again. Sessions are kept in memory, at most 1000, oldest dropped first, and are lost on restart.

## Retrieval chatbot

`app.py` serves `frontend/templates/index.html` and `POST /api/itinerary`. `rag/pipeline.py` retrieves records from a Chroma index built with `sentence-transformers/all-MiniLM-L6-v2` and asks Gemini to write the itinerary as JSON. It retrieves 5 records filtered by city. The first run builds the index in `chroma_db/`, which is not committed.

## Known limits

- Itineraries follow the ranked place list (interest score, then file order), not travel times or opening hours, although the data has both.
- The chat keyword list has no entry for Nashik, Shirdi, Srinagar, Tirupati or Nainital. Those are found only through "to X" or "visit X", which reads one word, so a multi-word city is cut after its first word. The list also holds cities with no data, such as Goa and Jaipur, which get the "no places" message.
- Costs and descriptions come from data files of unknown origin.
- `app.py` has no tests.
