"""
Tests for the LangGraph trip workflow, run against the real data files.

The first group pins the bug where place matching searched the whole
description text: a Paris trip returned London and New York places because
their descriptions mention Paris.
"""
from collections import Counter

import pytest
from fastapi.testclient import TestClient

import app1
from travel_graph import run_trip_workflow
from travel_tools import (
    destination_matches,
    load_jsonl_data,
    supported_destinations,
)


def plan(destination, days=3, travelers=2, budget_type="budget"):
    return run_trip_workflow({
        "destination": destination,
        "days": days,
        "travelers": travelers,
        "budget_type": budget_type,
    })


def destinations_of(result):
    return Counter(place["destination"] for place in result["recommended_places"])


# ---- destination matching ---------------------------------------------------

@pytest.mark.parametrize("city", ["Paris", "London", "Mumbai", "Delhi", "Udaipur"])
def test_only_places_from_the_requested_city_come_back(city):
    result = plan(city)

    assert result["status"] == "success"
    assert set(destinations_of(result)) == {city}


def test_itinerary_stays_in_the_requested_city():
    result = plan("Paris", days=5)

    for day in result["itinerary"].values():
        assert day["main_place"]["destination"] == "Paris"


def test_unknown_destination_gets_a_message_not_other_cities_places():
    result = plan("Tokyo")

    assert result["status"] == "partial_response"
    assert result["recommended_places"] == []
    assert "Tokyo" in result["message"]
    assert "Paris" in result["message"]
    assert "Paris" in result["supported_destinations"]
    # No budget or itinerary is made up for a place with no data.
    assert "itinerary" not in result
    assert "budget_breakdown" not in result


@pytest.mark.parametrize("typed, stored", [
    ("Banaras", "Varanasi"),
    ("Bangalore", "Bengaluru"),
    ("Bombay", "Mumbai"),
    ("New York", "New York City"),
    ("paris, france", "Paris"),
])
def test_common_spellings_find_the_stored_city(typed, stored):
    assert set(destinations_of(plan(typed))) == {stored}


def test_destination_matching_uses_whole_words():
    assert destination_matches("new york", "new york city")
    assert destination_matches("delhi", "delhi")
    assert not destination_matches("delhi", "delhivery")
    assert not destination_matches("york", "new yorkshire")
    assert not destination_matches("", "paris")
    assert not destination_matches("paris", "")


def test_places_are_not_listed_twice():
    keys = [(p["destination"], p["name"]) for p in load_jsonl_data()]

    assert len(keys) == len(set(keys))


def test_supported_destinations_lists_every_city_in_the_data():
    cities = supported_destinations()

    for city in ["Paris", "London", "New York City", "Mumbai", "Varanasi"]:
        assert city in cities


# ---- prices and budget ------------------------------------------------------

def test_every_place_has_a_numeric_cost_and_a_currency():
    for place in load_jsonl_data():
        assert isinstance(place["cost"], (int, float)), place["name"]
        assert place["currency"] in {"INR", "EUR", "USD", "GBP"}


@pytest.mark.parametrize("city, currency", [
    ("Paris", "EUR"),
    ("London", "GBP"),
    ("New York", "USD"),
    ("Varanasi", "INR"),
    ("Nashik", "INR"),
])
def test_currency_comes_from_the_price_column(city, currency):
    result = plan(city)

    assert {p["currency"] for p in result["recommended_places"]} == {currency}


def test_rupee_destination_gets_a_total_with_a_note():
    budget = plan("Delhi", days=2, travelers=2)["budget_breakdown"]

    assert budget["currency"] == "INR"
    assert isinstance(budget["total"], (int, float)) and budget["total"] > 0
    assert "default" in budget["note"]


def test_non_rupee_destination_gets_no_rupee_total():
    budget = plan("Paris", days=2, travelers=2)["budget_breakdown"]

    assert budget["currency"] == "EUR"
    assert budget["total"] is None
    assert budget["hotel"] is None
    # Entry prices are still summed, in euros.
    assert budget["activities"] > 0


# ---- chat endpoint ----------------------------------------------------------

@pytest.fixture
def client():
    app1.chat_sessions.clear()
    return TestClient(app1.app)


def ask(client, message, session_id=""):
    response = client.post("/chatbot", json={"session_id": session_id, "message": message})

    assert response.status_code == 200
    return response.json()


def test_chat_paris_itinerary_has_only_paris_places(client):
    body = ask(client, "itinerary for 3 days in Paris for 2 people economic budget")

    assert body["extracted_state"]["destination"] == "Paris"
    assert "Eiffel Tower" in body["reply"]
    assert "New York" not in body["reply"]
    assert "London" not in body["reply"]
    assert "₹" not in body["reply"]
    assert "€" in body["reply"]


def test_chat_unknown_city_says_so(client):
    body = ask(client, "plan a trip to Tokyo for 3 days with 2 people budget")

    assert "no places for 'Tokyo'" in body["reply"]
    assert "Paris" in body["reply"]


def test_chat_budget_for_paris_does_not_invent_a_total(client):
    body = ask(client, "show budget for 3 days in Paris for 2 people economic budget")

    assert "Total: not available" in body["reply"]


def test_chat_rupee_budget_shows_rupees(client):
    body = ask(client, "show budget for 3 days in Delhi for 2 people economic budget")

    assert "Total: ₹" in body["reply"]


def test_chat_destination_must_be_a_whole_word(client):
    state = ask(client, "I want a comparison of options")["extracted_state"]

    assert state["destination"] == ""


def test_to_visit_does_not_make_visit_the_destination(client):
    state = ask(client, "I want to visit Tokyo for 3 days")["extracted_state"]

    assert state["destination"] == "Tokyo"


def test_new_york_is_read_as_two_words(client):
    body = ask(client, "recommend places in New York for 2 days with 2 people budget")

    assert body["extracted_state"]["destination"] == "New York"
    assert "Statue of Liberty" in body["reply"]


# ---- app settings -----------------------------------------------------------

def test_debug_routes_are_off_by_default(client):
    assert client.get("/debug-data").status_code == 404
    assert client.get("/debug-destinations").status_code == 404


def test_destinations_route_lists_the_data(client):
    assert "Paris" in client.get("/destinations").json()["destinations"]


def test_cors_does_not_allow_credentials(client):
    response = client.options(
        "/plan-trip",
        headers={
            "Origin": "http://example.com",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert "access-control-allow-credentials" not in response.headers


def test_session_store_is_capped():
    app1.chat_sessions.clear()

    for number in range(app1.MAX_SESSIONS + 50):
        app1.remember_session(f"s{number}", {})

    assert len(app1.chat_sessions) == app1.MAX_SESSIONS
    assert "s0" not in app1.chat_sessions
    assert f"s{app1.MAX_SESSIONS + 49}" in app1.chat_sessions
