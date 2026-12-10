from typing import Dict, Any, List, Optional
import os
import re
import json


# Resolved from this file, not from the current directory, so the app finds
# its data no matter where it is started from.
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


# --------------------------------------------------
# BASIC HELPERS
# --------------------------------------------------

def clean_text(value: Any) -> str:
    return str(value).lower().strip()


def get_first_value(data: Dict[str, Any], keys: List[str], default: Any = "") -> Any:
    for key in keys:
        if key in data and data[key] not in [None, ""]:
            return data[key]
    return default


def find_key_by_keywords(data: Dict[str, Any], keywords: List[str], default: Any = "") -> Any:
    """
    Finds value even if column name is slightly different.
    Example:
    tourist_spot_name, placeTitle, attractionName, city_name, etc.
    """

    for key, value in data.items():
        key_lower = key.lower().replace("_", " ").replace("-", " ")

        for keyword in keywords:
            if keyword in key_lower and value not in [None, ""]:
                return value

    return default


def place_to_search_text(place: Dict[str, Any]) -> str:
    parts = []

    for key, value in place.items():
        parts.append(f"{key}: {value}")

    return " ".join(parts).lower()


# Alternative spellings people type for cities that are stored under another
# name in the data files. Keys and values are lower case.
DESTINATION_ALIASES = {
    "banaras": "varanasi",
    "benares": "varanasi",
    "bangalore": "bengaluru",
    "bombay": "mumbai",
    "puducherry": "pondicherry",
    "nyc": "new york city",
}


def destination_matches(wanted: str, place_destination: str) -> bool:
    """
    True when the requested destination is the place's own destination field.

    Only the destination field is compared. Searching the whole description
    text made a Paris trip return London and New York places whenever their
    descriptions mentioned Paris.
    """
    wanted = DESTINATION_ALIASES.get(wanted, wanted)

    if not wanted or not place_destination:
        return False

    if wanted == place_destination:
        return True

    # Whole-word containment in either direction, so "new york" matches
    # "new york city" and "paris, france" matches "paris", but "delhi" does
    # not match a destination such as "delhivery".
    return bool(
        re.search(r"\b" + re.escape(wanted) + r"\b", place_destination)
        or re.search(r"\b" + re.escape(place_destination) + r"\b", wanted)
    )


# Currency of a price column is read from its name, for example
# entry_fee_eur_estimate. Files without a currency in the column name are the
# Indian city files, whose prices are rupees.
CURRENCY_SYMBOLS = {
    "INR": "₹",
    "EUR": "€",
    "USD": "$",
    "GBP": "£",
}


def currency_symbol(currency: str) -> str:
    return CURRENCY_SYMBOLS.get(currency, f"{currency} ")


def parse_number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None

    if isinstance(value, (int, float)):
        return float(value)

    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def find_price_and_currency(place: Dict[str, Any]) -> tuple:
    """
    Returns (cost, currency). Only numeric values count as a cost, so the
    text column cost_category ("Premium", "Free") is never used as a price.
    """
    for key, value in place.items():
        match = re.fullmatch(
            r"(?:entry_fee|ticket_price|price|cost)_([a-z]{3})(?:_estimate)?",
            key.lower()
        )

        number = parse_number(value)

        if match and number is not None:
            return number, match.group(1).upper()

    return None, "INR"


# --------------------------------------------------
# NORMALIZE JSONL RECORD
# --------------------------------------------------

def normalize_place(place: Dict[str, Any]) -> Dict[str, Any]:
    """
    Converts any JSONL row into common fields:
    destination, name, category, description, cost, time_required
    """

    normalized = place.copy()

    destination = get_first_value(
        place,
        [
            "destination",
            "Destination",
            "city",
            "City",
            "location",
            "Location",
            "place_city",
            "Place City",
            "state",
            "State",
            "district",
            "District"
        ],
        ""
    )

    if not destination:
        destination = find_key_by_keywords(
            place,
            [
                "destination",
                "city",
                "location",
                "state",
                "district"
            ],
            ""
        )

    name = get_first_value(
        place,
        [
            "name",
            "Name",
            "place_name",
            "Place Name",
            "place",
            "Place",
            "title",
            "Title",
            "attraction",
            "Attraction",
            "spot",
            "Spot",
            "tourist_place",
            "Tourist Place",
            "tourist_spot",
            "Tourist Spot",
            "monument",
            "Monument",
            "landmark",
            "Landmark"
        ],
        ""
    )

    if not name:
        name = find_key_by_keywords(
            place,
            [
                "place name",
                "place",
                "name",
                "title",
                "attraction",
                "spot",
                "tourist",
                "monument",
                "landmark"
            ],
            ""
        )

    category = get_first_value(
        place,
        [
            "category",
            "Category",
            "type",
            "Type",
            "tags",
            "Tags",
            "interest",
            "Interest",
            "theme",
            "Theme",
            "place_type",
            "Place Type"
        ],
        ""
    )

    if not category:
        category = find_key_by_keywords(
            place,
            [
                "category",
                "type",
                "tag",
                "theme",
                "interest"
            ],
            "general"
        )

    description = get_first_value(
        place,
        [
            "description",
            "Description",
            "about",
            "About",
            "details",
            "Details",
            "summary",
            "Summary",
            "info",
            "Info",
            "overview",
            "Overview"
        ],
        ""
    )

    if not description:
        description = find_key_by_keywords(
            place,
            [
                "description",
                "about",
                "detail",
                "summary",
                "info",
                "overview"
            ],
            "Explore this attraction."
        )

    cost = get_first_value(
        place,
        [
            "cost",
            "Cost",
            "price",
            "Price",
            "entry_fee",
            "Entry Fee",
            "ticket_price",
            "Ticket Price",
            "avg_cost",
            "Average Cost",
            "budget",
            "Budget"
        ],
        ""
    )

    # normalize_place runs more than once on the same record, so keep a
    # currency that was already worked out.
    currency = place.get("currency", "INR")

    if cost == "":
        # Price columns that name their currency, e.g. entry_fee_eur_estimate.
        price, currency = find_price_and_currency(place)

        if price is not None:
            cost = price

    if cost == "":
        # Any other column that looks like a price. Only numbers count, so a
        # text column such as cost_category ("Premium") is never used.
        for key, value in place.items():
            key_lower = key.lower()

            if (
                any(word in key_lower for word in ["cost", "price", "fee", "ticket", "budget"])
                and parse_number(value) is not None
            ):
                cost = parse_number(value)
                break

    if cost == "":
        cost = 500

    time_required = get_first_value(
        place,
        [
            "time_required",
            "Time Required",
            "duration",
            "Duration",
            "visit_duration",
            "Visit Duration",
            "avg_time",
            "Average Time",
            "time",
            "Time"
        ],
        ""
    )

    if not time_required:
        time_required = find_key_by_keywords(
            place,
            [
                "time",
                "duration",
                "visit"
            ],
            "Not available"
        )

    normalized["destination"] = destination
    normalized["name"] = name if name else "Recommended Place"
    normalized["category"] = category if category else "general"
    normalized["description"] = description if description else "Explore this attraction."
    normalized["cost"] = cost
    normalized["currency"] = currency
    normalized["time_required"] = time_required if time_required else "Not available"

    return normalized


# --------------------------------------------------
# LOAD JSONL DATA
# --------------------------------------------------

def load_jsonl_data() -> List[Dict[str, Any]]:
    records = []

    if not os.path.exists(DATA_DIR):
        raise ValueError("data folder not found. Please create a data folder.")

    seen = set()

    for file_name in sorted(os.listdir(DATA_DIR)):
        if not file_name.endswith(".jsonl"):
            continue

        file_path = os.path.join(DATA_DIR, file_name)

        with open(file_path, "r", encoding="utf-8") as file:
            for line_number, line in enumerate(file, start=1):
                line = line.strip()

                if not line:
                    continue

                try:
                    raw_record = json.loads(line)
                    normalized_record = normalize_place(raw_record)

                    # The Banaras and Varanasi files list many of the same
                    # places. Keep the first copy of each (destination, name).
                    key = (
                        clean_text(normalized_record["destination"]),
                        clean_text(normalized_record["name"])
                    )

                    if key in seen:
                        continue

                    seen.add(key)
                    records.append(normalized_record)

                except json.JSONDecodeError as e:
                    print(f"Invalid JSON in {file_name}, line {line_number}: {e}")

    if not records:
        raise ValueError("No records found in .jsonl files inside data folder.")

    return records


def supported_destinations() -> List[str]:
    """Destination names that exist in the data files, sorted."""
    return sorted({record["destination"] for record in load_jsonl_data()})


# --------------------------------------------------
# ORCHESTRATOR
# --------------------------------------------------

def orchestrator(state: Dict[str, Any]) -> Dict[str, Any]:
    missing_fields = []

    destination = state.get("destination")
    days = state.get("days")
    travelers = state.get("travelers")
    budget_type = state.get("budget_type")

    if not destination:
        missing_fields.append("destination")

    if not days:
        missing_fields.append("days")

    if not travelers:
        missing_fields.append("travelers")

    if not budget_type:
        missing_fields.append("budget_type")

    if not destination:
        next_step = "ask_missing_value"
    elif missing_fields:
        next_step = "partial_plan"
    else:
        next_step = "full_plan"

    return {
        "missing_fields": missing_fields,
        "next_step": next_step
    }


# --------------------------------------------------
# ASK MISSING VALUE
# --------------------------------------------------

def ask_missing_value(state: Dict[str, Any]) -> Dict[str, Any]:
    missing_fields = state.get("missing_fields", [])

    questions = {
        "destination": "Please provide your travel destination.",
        "days": "How many days are you planning for the trip?",
        "travelers": "How many travelers are going?",
        "budget_type": "What is your budget type? Example: budget, mid-range, luxury."
    }

    return {
        "final_response": {
            "status": "missing_input",
            "message": "Some required information is missing.",
            "missing_fields": missing_fields,
            "questions": [
                questions[field]
                for field in missing_fields
                if field in questions
            ]
        }
    }


# --------------------------------------------------
# TOOL 1: RAG SEARCH
# --------------------------------------------------

def rag_search(state: Dict[str, Any]) -> Dict[str, Any]:
    destination = clean_text(state.get("destination", ""))

    all_places = load_jsonl_data()

    matched_places = []

    for place in all_places:
        place = normalize_place(place)

        place_destination = clean_text(place.get("destination", ""))

        if destination_matches(destination, place_destination):
            matched_places.append(place)

    retrieved_context = []

    for place in matched_places:
        retrieved_context.append({
            "content": json.dumps(place, ensure_ascii=False),
            "search_text": place_to_search_text(place),
            "metadata": place
        })

    return {
        "retrieved_context": retrieved_context
    }


# --------------------------------------------------
# TOOL 2: RECOMMEND PLACES
# --------------------------------------------------

def recommend_places(state: Dict[str, Any]) -> Dict[str, Any]:
    destination = clean_text(state.get("destination", ""))

    interests = [
        clean_text(item)
        for item in state.get("interests", [])
    ]

    retrieved_context = state.get("retrieved_context", [])
    recommended_places = []

    for item in retrieved_context:
        content = item.get("content", "")
        search_text = item.get("search_text", "")

        try:
            place_data = json.loads(content)
        except Exception:
            place_data = item.get("metadata", {})

        place_data = normalize_place(place_data)

        score = 0

        place_destination = clean_text(place_data.get("destination", ""))
        name = clean_text(place_data.get("name", ""))
        category = clean_text(place_data.get("category", ""))
        description = clean_text(place_data.get("description", ""))

        if destination_matches(destination, place_destination):
            score += 20

        if interests:
            for interest in interests:
                if interest in search_text:
                    score += 5

                if interest in name:
                    score += 3

                if interest in category:
                    score += 4

                if interest in description:
                    score += 2
        else:
            score += 1

        place_data["score"] = score
        recommended_places.append(place_data)

    recommended_places = sorted(
        recommended_places,
        key=lambda x: x.get("score", 0),
        reverse=True
    )

    return {
        "recommended_places": recommended_places
    }


# --------------------------------------------------
# PARTIAL RESPONSE
# --------------------------------------------------

def partial_response_node(state: Dict[str, Any]) -> Dict[str, Any]:
    recommended_places = state.get("recommended_places", [])

    if not recommended_places:
        destinations = supported_destinations()

        return {
            "final_response": {
                "status": "partial_response",
                "message": (
                    f"I have no places for '{state.get('destination')}' in my data. "
                    "I only know these destinations: " + ", ".join(destinations) + "."
                ),
                "destination": state.get("destination"),
                "recommended_places": [],
                "missing_fields": state.get("missing_fields", []),
                "supported_destinations": destinations
            }
        }

    return {
        "final_response": {
            "status": "partial_response",
            "message": "Recommended places are ready. Please provide missing details to generate budget and itinerary.",
            "destination": state.get("destination"),
            "recommended_places": recommended_places,
            "missing_fields": state.get("missing_fields", [])
        }
    }


# --------------------------------------------------
# TOOL 3: ESTIMATE BUDGET
# --------------------------------------------------

def estimate_budget(state: Dict[str, Any]) -> Dict[str, Any]:
    days = int(state.get("days", 1))
    travelers = int(state.get("travelers", 1))
    budget_type = clean_text(state.get("budget_type", "budget"))
    recommended_places = state.get("recommended_places", [])

    if days <= 0:
        days = 1

    if travelers <= 0:
        travelers = 1

    if budget_type == "luxury":
        hotel_per_day = 6000
        food_per_day = 1500
        transport_per_day = 1200

    elif budget_type == "mid-range":
        hotel_per_day = 3000
        food_per_day = 800
        transport_per_day = 700

    else:
        hotel_per_day = 1200
        food_per_day = 400
        transport_per_day = 300

    # Entry prices come from the data files, in the currency of each file.
    # Hotel, food and transport are fixed per-day rates written in rupees
    # above. They are rough defaults, not live prices.
    currency = "INR"

    if recommended_places:
        currency = recommended_places[0].get("currency", "INR")

    activity_total = 0

    for index in range(days):
        if recommended_places:
            place = recommended_places[index % len(recommended_places)]
            cost = parse_number(place.get("cost", 500))

            if cost is None:
                cost = 500

            activity_total += int(cost) * travelers

    if currency != "INR":
        # The rupee defaults cannot be applied to a trip priced in another
        # currency, and no exchange rate is available here. Report only the
        # entry prices, which are in the data's own currency.
        return {
            "budget_breakdown": {
                "currency": currency,
                "hotel": None,
                "food": None,
                "transport": None,
                "activities": activity_total,
                "total": None,
                "per_person": None,
                "note": (
                    f"Only entry prices ({currency}) are available for this destination. "
                    "No hotel, food or transport estimate."
                )
            }
        }

    hotel_total = hotel_per_day * days
    food_total = food_per_day * days * travelers
    transport_total = transport_per_day * days

    total = hotel_total + food_total + transport_total + activity_total

    return {
        "budget_breakdown": {
            "currency": "INR",
            "hotel": hotel_total,
            "food": food_total,
            "transport": transport_total,
            "activities": activity_total,
            "total": total,
            "per_person": round(total / travelers, 2),
            "note": (
                "Hotel, food and transport use fixed default rates per day. "
                "Entry prices come from the data files."
            )
        }
    }


# --------------------------------------------------
# TOOL 4: GENERATE ITINERARY
# --------------------------------------------------

def generate_itinerary(state: Dict[str, Any]) -> Dict[str, Any]:
    days = int(state.get("days", 1))
    recommended_places = state.get("recommended_places", [])

    if days <= 0:
        days = 1

    itinerary = {}

    if not recommended_places:
        for day in range(1, days + 1):
            itinerary[f"day_{day}"] = {
                "morning": "No place found for this destination in the data.",
                "afternoon": "Try one of the destinations the data covers.",
                "evening": "Add a data file for this destination to extend the app."
            }

        return {
            "itinerary": itinerary
        }

    for day in range(1, days + 1):
        place_index = (day - 1) % len(recommended_places)
        place = normalize_place(recommended_places[place_index])

        itinerary[f"day_{day}"] = {
            "morning": f"Visit {place.get('name', 'Recommended Place')}",
            "afternoon": f"Explore nearby {place.get('category', 'general')} attractions",
            "evening": "Try local food, shopping, or leisure walk",
            "main_place": {
                "name": place.get("name", "Recommended Place"),
                "destination": place.get("destination", ""),
                "category": place.get("category", "general"),
                "description": place.get("description", "Explore this attraction."),
                "cost": place.get("cost", "Not available"),
                "currency": place.get("currency", "INR"),
                "time_required": place.get("time_required", "Not available")
            }
        }

    return {
        "itinerary": itinerary
    }


# --------------------------------------------------
# TOOL 5: GROUP PLAN
# --------------------------------------------------

def group_plan(state: Dict[str, Any]) -> Dict[str, Any]:
    members = state.get("members", [])

    if not members:
        return {
            "group_plan_result": {
                "is_group_trip": False,
                "message": "Solo trip plan generated."
            }
        }

    interest_count = {}

    for member in members:
        for interest in member.get("interests", []):
            key = clean_text(interest)
            interest_count[key] = interest_count.get(key, 0) + 1

    common_interests = sorted(
        interest_count,
        key=interest_count.get,
        reverse=True
    )

    return {
        "group_plan_result": {
            "is_group_trip": True,
            "common_interests": common_interests,
            "message": "Group plan optimized using common interests."
        }
    }


# --------------------------------------------------
# FINAL RESPONSE
# --------------------------------------------------

def final_response_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "final_response": {
            "status": "success",
            "destination": state.get("destination"),
            "interests": state.get("interests", []),
            "days": state.get("days"),
            "travelers": state.get("travelers"),
            "budget_type": state.get("budget_type"),
            "recommended_places": state.get("recommended_places", []),
            "budget_breakdown": state.get("budget_breakdown", {}),
            "itinerary": state.get("itinerary", {}),
            "group_plan": state.get("group_plan_result", {})
        }
    }