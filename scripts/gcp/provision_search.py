"""Create (or reuse) the Vertex AI Search data store and app for the store documents.

Idempotent: existing resources are reused. Steps:
1. Data store with layout-based chunking (required for CHUNKS search mode; chunking
   cannot be enabled later).
2. Import the PDFs from Cloud Storage (data_schema="content").
3. Search app (engine) on the Enterprise tier, linked to the data store.
4. Wait until a test query returns chunks (indexing finishes after the import).

Usage: python scripts/gcp/provision_search.py --bucket BUCKET [--data-store-id ID] [--engine-id ID]
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from google.api_core.client_options import ClientOptions
from google.api_core.exceptions import AlreadyExists, NotFound
from google.cloud import discoveryengine_v1 as de

LOCATION = "global"


def client_options(project: str) -> ClientOptions:
    return ClientOptions(quota_project_id=project)


def ensure_data_store(project: str, data_store_id: str) -> None:
    client = de.DataStoreServiceClient(client_options=client_options(project))
    name = client.data_store_path(project, LOCATION, data_store_id)
    try:
        store = client.get_data_store(name=name)
        chunked = bool(store.document_processing_config.chunking_config.layout_based_chunking_config.chunk_size)
        print(f"data store {data_store_id} exists (chunking: {chunked})")
        if not chunked:
            sys.exit("existing data store has no chunking; pass a new --data-store-id")
        return
    except NotFound:
        pass
    dpc = de.DocumentProcessingConfig
    store = de.DataStore(
        display_name="Betty's Bird Boutique documents",
        industry_vertical=de.IndustryVertical.GENERIC,
        solution_types=[de.SolutionType.SOLUTION_TYPE_SEARCH],
        content_config=de.DataStore.ContentConfig.CONTENT_REQUIRED,
        document_processing_config=dpc(
            default_parsing_config=dpc.ParsingConfig(layout_parsing_config=dpc.ParsingConfig.LayoutParsingConfig()),
            chunking_config=dpc.ChunkingConfig(
                layout_based_chunking_config=dpc.ChunkingConfig.LayoutBasedChunkingConfig(
                    chunk_size=500, include_ancestor_headings=True
                )
            ),
        ),
    )
    operation = client.create_data_store(
        request=de.CreateDataStoreRequest(
            parent=client.collection_path(project, LOCATION, "default_collection"),
            data_store_id=data_store_id,
            data_store=store,
        )
    )
    operation.result(timeout=600)
    print(f"data store {data_store_id} created")


def import_documents(project: str, data_store_id: str, bucket: str) -> None:
    client = de.DocumentServiceClient(client_options=client_options(project))
    operation = client.import_documents(
        request=de.ImportDocumentsRequest(
            parent=client.branch_path(project, LOCATION, data_store_id, "default_branch"),
            gcs_source=de.GcsSource(input_uris=[f"gs://{bucket}/docs/*.pdf"], data_schema="content"),
            reconciliation_mode=de.ImportDocumentsRequest.ReconciliationMode.FULL,
        )
    )
    result = operation.result(timeout=1200)
    errors = list(result.error_samples)
    print(f"import finished ({len(errors)} error samples)")
    for error in errors[:5]:
        print(f"  import error: {error.message}")


def ensure_engine(project: str, engine_id: str, data_store_id: str) -> None:
    client = de.EngineServiceClient(client_options=client_options(project))
    engine = de.Engine(
        display_name="Betty's Bird Boutique search",
        industry_vertical=de.IndustryVertical.GENERIC,
        solution_type=de.SolutionType.SOLUTION_TYPE_SEARCH,
        data_store_ids=[data_store_id],
        search_engine_config=de.Engine.SearchEngineConfig(search_tier=de.SearchTier.SEARCH_TIER_ENTERPRISE),
    )
    try:
        operation = client.create_engine(
            request=de.CreateEngineRequest(
                parent=client.collection_path(project, LOCATION, "default_collection"),
                engine_id=engine_id,
                engine=engine,
            )
        )
        operation.result(timeout=600)
        print(f"engine {engine_id} created")
    except AlreadyExists:
        print(f"engine {engine_id} exists")


def wait_until_searchable(project: str, engine_id: str, timeout_s: int = 900) -> None:
    client = de.SearchServiceClient(client_options=client_options(project))
    serving_config = (
        f"projects/{project}/locations/{LOCATION}/collections/default_collection/"
        f"engines/{engine_id}/servingConfigs/default_config"
    )
    spec = de.SearchRequest.ContentSearchSpec(search_result_mode=de.SearchRequest.ContentSearchSpec.SearchResultMode.CHUNKS)
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        pager = client.search(de.SearchRequest(serving_config=serving_config, query="Thursday hours", page_size=3, content_search_spec=spec))
        chunks = [r.chunk.content for r in pager.results if r.chunk.content]
        if chunks:
            print(f"searchable: {chunks[0][:80]!r}")
            return
        print("waiting for indexing ...")
        time.sleep(30)
    sys.exit("timed out waiting for indexing")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--data-store-id", default="betty-docs")
    parser.add_argument("--engine-id", default="betty-search-app")
    parser.add_argument("--skip-import", action="store_true")
    args = parser.parse_args()
    project = os.environ["GOOGLE_CLOUD_PROJECT"]

    ensure_data_store(project, args.data_store_id)
    if not args.skip_import:
        import_documents(project, args.data_store_id, args.bucket)
    ensure_engine(project, args.engine_id, args.data_store_id)
    wait_until_searchable(project, args.engine_id)


if __name__ == "__main__":
    main()
