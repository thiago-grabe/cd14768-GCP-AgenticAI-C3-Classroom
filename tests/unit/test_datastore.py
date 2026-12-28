"""Unit tests for the Vertex AI Search tool, using real discoveryengine types and a
mocked client (no network)."""

from __future__ import annotations

from unittest import mock

import pytest
from google.api_core.exceptions import PermissionDenied
from google.cloud import discoveryengine_v1 as discoveryengine

CSS = discoveryengine.SearchRequest.ContentSearchSpec


def make_result(content, title="bettys-hours", previous=(), following=()):
    chunk = discoveryengine.Chunk(
        content=content,
        document_metadata=discoveryengine.Chunk.DocumentMetadata(title=title, uri=f"gs://bucket/{title}.pdf"),
        chunk_metadata=discoveryengine.Chunk.ChunkMetadata(
            previous_chunks=[discoveryengine.Chunk(content=c) for c in previous],
            next_chunks=[discoveryengine.Chunk(content=c) for c in following],
        ),
    )
    return discoveryengine.SearchResponse.SearchResult(chunk=chunk)


@pytest.fixture
def datastore(starter):
    return starter.datastore


@pytest.fixture
def search_client(datastore):
    with mock.patch.object(datastore.discoveryengine, "SearchServiceClient") as cls:
        cls.return_value.search.return_value.results = [
            make_result("Thursday: 9am - 5pm", previous=["Wednesday: 8am - 8pm"], following=["Friday: 9am - 3pm"]),
            make_result("   "),
            make_result("Thursday: 9am - 5pm", previous=["Wednesday: 8am - 8pm"], following=["Friday: 9am - 3pm"]),
        ]
        yield cls


def test_search_builds_a_typed_request_for_chunks(datastore, search_client):
    datastore.search("my-proj", "global", "my-app", "thursday hours")

    (request,), _ = search_client.return_value.search.call_args
    assert isinstance(request, discoveryengine.SearchRequest)
    assert request.serving_config == (
        "projects/my-proj/locations/global/collections/default_collection/engines/my-app/servingConfigs/default_config"
    )
    assert request.query == "thursday hours"
    assert request.page_size == datastore.PAGE_SIZE
    assert request.content_search_spec.search_result_mode == CSS.SearchResultMode.CHUNKS
    assert request.query_expansion_spec.condition == discoveryengine.SearchRequest.QueryExpansionSpec.Condition.AUTO
    assert request.spell_correction_spec.mode == discoveryengine.SearchRequest.SpellCorrectionSpec.Mode.AUTO


def test_search_sets_quota_project_and_endpoint(datastore, search_client):
    datastore.search("my-proj", "global", "my-app", "q")
    options = search_client.call_args.kwargs["client_options"]
    assert options.quota_project_id == "my-proj" and options.api_endpoint is None

    datastore.search("my-proj", "us", "my-app", "q")
    options = search_client.call_args.kwargs["client_options"]
    assert options.api_endpoint == "us-discoveryengine.googleapis.com"


def test_search_returns_one_labelled_string_per_distinct_non_empty_chunk(datastore, search_client):
    results = datastore.search("p", "global", "e", "thursday")
    assert results == ["[bettys-hours] Thursday: 9am - 5pm"]


def test_result_to_string_falls_back_to_uri_when_title_missing(datastore):
    result = make_result("Pip the budgie", title="")
    assert datastore._result_to_string(result).startswith("[gs://bucket/.pdf] Pip the budgie")


def test_tool_reads_settings_from_env_with_defaults(datastore, monkeypatch):
    for name in ("DATASTORE_PROJECT_ID", "DATASTORE_LOCATION", "DATASTORE_ENGINE_ID"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "fallback-proj")
    with mock.patch.object(datastore, "search", return_value=["x"]) as search:
        assert datastore.search_store_documents("hours") == ["x"]
    search.assert_called_once_with(
        project_id="fallback-proj", location="global", engine_id="betty-search-app", search_query="hours"
    )

    monkeypatch.setenv("DATASTORE_PROJECT_ID", "ds-proj")
    monkeypatch.setenv("DATASTORE_LOCATION", "us")
    monkeypatch.setenv("DATASTORE_ENGINE_ID", "app-1")
    with mock.patch.object(datastore, "search", return_value=["x"]) as search:
        datastore.search_store_documents("hours")
    search.assert_called_once_with(project_id="ds-proj", location="us", engine_id="app-1", search_query="hours")


def test_tool_reports_empty_results_explicitly(datastore):
    with mock.patch.object(datastore, "search", return_value=[]):
        assert datastore.search_store_documents("unicorns") == ["No store documents matched this question."]


def test_tool_reports_api_errors_instead_of_crashing(datastore, caplog):
    with mock.patch.object(datastore, "search", side_effect=PermissionDenied("no access")):
        (message,) = datastore.search_store_documents("hours")
    assert message.startswith("The store document search is unavailable right now")
    assert "Vertex AI Search request failed" in caplog.text


def test_tool_fails_fast_without_a_project(datastore, monkeypatch):
    monkeypatch.delenv("DATASTORE_PROJECT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    with mock.patch.object(datastore, "search") as search:
        (message,) = datastore.search_store_documents("hours")
    search.assert_not_called()
    assert "not configured" in message
