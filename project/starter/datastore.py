import logging
import os

from google.api_core.client_options import ClientOptions
from google.api_core.exceptions import GoogleAPICallError
from google.auth.exceptions import GoogleAuthError
from google.cloud import discoveryengine_v1 as discoveryengine

# Definition of a tool that accesses a Vertex AI Search Datastore

#
# This is based on code provided by Google at
# https://cloud.google.com/generative-ai-app-builder/docs/samples/genappbuilder-search
#
# Changes from the Google sample, and why:
# - The request is built with the typed classes from google.cloud.discoveryengine_v1
#   (SearchRequest, SearchRequest.ContentSearchSpec, SearchRequest.QueryExpansionSpec,
#   SearchRequest.SpellCorrectionSpec) instead of
#   plain dicts, so field names are checked when the request is created. Some IDEs
#   cannot see these Protobuf-generated classes and may show a warning, but they
#   work fine. The definitions are documented at
#   https://cloud.google.com/python/docs/reference/discoveryengine/latest/google.cloud.discoveryengine_v1.types
# - The content search spec asks for CHUNKS instead of whole documents. The
#   datastore was created with layout-based chunking (about 500 tokens per chunk),
#   so each result is a self-contained passage of the original PDF text that the
#   agent can quote. Whole documents or neighbouring chunks are not requested:
#   tool results stay in the conversation history, so short passages keep every
#   later model call small and fast.
# - Query expansion and spell correction are set to AUTO so that short or misspelled
#   customer questions ("thrusday hours") still match the documents.
# - The quota project is set explicitly, because Vertex AI Search needs one when it
#   is called with user credentials (Application Default Credentials).
# - Only the first page of results is read. Iterating the pager would request, and
#   bill, additional pages that the agent does not need.
#

logger = logging.getLogger(__name__)

# The store documents are short, so a handful of passages is enough to answer a
# question while keeping the tool response small for the model.
PAGE_SIZE = 3


def search(
    project_id: str,
    location: str,
    engine_id: str,
    search_query: str,
) -> list[str]:
    """Queries a Vertex AI Search app and returns matching passages as text.

    Args:
        project_id: Google Cloud project that owns the search app.
        location: Location of the app, "global" or a multi-region such as "us".
        engine_id: ID of the Vertex AI Search app (engine), not of the data store.
        search_query: The text to search for.

    Returns:
        One string per matching chunk on the first page of results, each prefixed
        with the title of the document it came from.
    """
    #  For more information, refer to:
    # https://cloud.google.com/generative-ai-app-builder/docs/locations#specify_a_multi-region_for_your_data_store
    client_options = ClientOptions(
        api_endpoint=(
            f"{location}-discoveryengine.googleapis.com" if location != "global" else None
        ),
        quota_project_id=project_id,
    )

    # Create a client
    client = discoveryengine.SearchServiceClient(client_options=client_options)

    # The full resource name of the search app serving config
    serving_config = f"projects/{project_id}/locations/{location}/collections/default_collection/engines/{engine_id}/servingConfigs/default_config"

    # Return chunks (passages of the documents) instead of whole documents.
    content_search_spec = discoveryengine.SearchRequest.ContentSearchSpec(
        search_result_mode=discoveryengine.SearchRequest.ContentSearchSpec.SearchResultMode.CHUNKS,
    )

    request = discoveryengine.SearchRequest(
        serving_config=serving_config,
        query=search_query,
        page_size=PAGE_SIZE,
        content_search_spec=content_search_spec,
        query_expansion_spec=discoveryengine.SearchRequest.QueryExpansionSpec(
            condition=discoveryengine.SearchRequest.QueryExpansionSpec.Condition.AUTO,
        ),
        spell_correction_spec=discoveryengine.SearchRequest.SpellCorrectionSpec(
            mode=discoveryengine.SearchRequest.SpellCorrectionSpec.Mode.AUTO,
        ),
    )

    page_result = client.search(request)

    # Convert each result on the first page into a text passage, skipping duplicates.
    results = []
    for result in page_result.results:
        passage = _result_to_string(result)
        if passage and passage not in results:
            results.append(passage)
    return results


def _result_to_string(result: discoveryengine.SearchResponse.SearchResult) -> str:
    """Turns one chunk search result into a passage labelled with its document title.

    Args:
        result: A search result returned in CHUNKS mode.

    Returns:
        The passage text prefixed with "[document title]", or an empty string when
        the result has no text.
    """
    chunk = result.chunk
    text = chunk.content.strip()
    if not text:
        return ""
    title = chunk.document_metadata.title or chunk.document_metadata.uri or "Store document"
    return f"[{title}] {text}"


def search_store_documents(search_query: str) -> list[str]:
    """Searches the documents of Betty's Bird Boutique for information about the store.

    Use it for store hours, the store location, the history of the store, Betty and
    her family, the staff and their birds, and store policies. The results are
    passages taken from the store's own documents.

    Args:
        search_query: What the customer wants to know about the store, for example
            "opening hours on Thursday" or "who is Betty".

    Returns:
        A list of passages from the store documents, each starting with the document
        title in brackets, or a single message saying that nothing matched or that
        the search could not be completed.
    """
    project_id = os.environ.get("DATASTORE_PROJECT_ID", os.environ.get("GOOGLE_CLOUD_PROJECT", ""))
    location = os.environ.get("DATASTORE_LOCATION", "global")
    engine_id = os.environ.get("DATASTORE_ENGINE_ID", "betty-search-app")
    if not project_id:
        logger.error("DATASTORE_PROJECT_ID and GOOGLE_CLOUD_PROJECT are both unset")
        return ["The store document search is not configured (no Google Cloud project is set)."]

    try:
        results = search(
            project_id=project_id,
            location=location,
            engine_id=engine_id,
            search_query=search_query,
        )
    except (GoogleAPICallError, GoogleAuthError) as error:
        logger.exception("Vertex AI Search request failed for query %r", search_query)
        return [f"The store document search is unavailable right now ({error})."]

    if not results:
        return ["No store documents matched this question."]
    return results
