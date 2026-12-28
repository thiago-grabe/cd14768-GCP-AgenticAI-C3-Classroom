"""Live checks of each tool on its own: Toolbox + MySQL, Vertex AI Search, Google Search grounding."""

from __future__ import annotations

import json
import os

import pymysql
import pytest
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from toolbox_core import ToolboxSyncClient

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def price_tool(live_environment):
    client = ToolboxSyncClient(os.environ["TOOLBOX_URL"])
    yield client.load_tool("get-product-price")
    client.close()


def rows(raw) -> list[dict]:
    """Toolbox returns null for no rows, an object for one row and a list for several."""
    data = json.loads(raw) if isinstance(raw, str) else raw
    if data is None:
        return []
    return [data] if isinstance(data, dict) else list(data)


def test_price_lookup_finds_millet(price_tool):
    result = rows(price_tool(product_name="Millet"))
    assert [(r["product_name"], float(r["price"])) for r in result] == [("Millet", 8.0)]


def test_price_lookup_matches_partial_names(price_tool):
    names = {r["product_name"] for r in rows(price_tool(product_name="seed"))}
    assert {"Bird Seed Mix", "Sunflower Seeds"} <= names


def test_price_lookup_not_found_returns_no_rows(price_tool):
    assert rows(price_tool(product_name="unicorn saddle")) == []


def test_price_lookup_is_parameterized_against_sql_injection(price_tool):
    assert rows(price_tool(product_name="' OR '1'='1")) == []


def test_mysql_reader_user_is_read_only(live_environment):
    connection = pymysql.connect(
        host=os.environ["MYSQL_HOST"], port=int(os.environ["MYSQL_PORT"]),
        user=os.environ["MYSQL_USER"], password=os.environ["MYSQL_PASSWORD"], database="betty",
    )
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM products")
        assert cursor.fetchone()[0] >= 10
        with pytest.raises(pymysql.err.OperationalError) as denied:
            cursor.execute("INSERT INTO products (product_name, price) VALUES ('x', 1)")
        assert denied.value.args[0] == 1142  # command denied
    connection.close()


def test_datastore_returns_thursday_hours_passage(live_starter):
    passages = live_starter.datastore.search_store_documents("When are you open on Thursday?")
    assert any("Thursday: 9am - 5pm" in p for p in passages), passages


def test_datastore_returns_betty_history_passage(live_starter):
    passages = live_starter.datastore.search_store_documents("Who is Betty?")
    assert any("Betty Winger" in p for p in passages), passages


async def test_search_agent_answers_with_visible_sources(live_starter):
    sessions = InMemorySessionService()
    runner = Runner(app_name="search", agent=live_starter.search_agent.search_agent, session_service=sessions)
    session = await sessions.create_session(app_name="search", user_id="tester")
    answer = ""
    message = types.Content(role="user", parts=[types.Part(text="What do budgies eat?")])
    async for event in runner.run_async(user_id="tester", session_id=session.id, new_message=message):
        if event.is_final_response() and event.content:
            answer = "".join(p.text or "" for p in event.content.parts if not p.thought)
    assert "Sources:" in answer and "http" in answer, answer
    assert any(word in answer.lower() for word in ("seed", "pellet"))
