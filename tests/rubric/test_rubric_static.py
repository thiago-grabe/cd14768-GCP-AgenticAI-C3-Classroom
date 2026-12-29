"""One test per project rubric bullet that can be checked from the code.

Run `pytest tests/rubric -v` to get a readable checklist. Screenshot-based rubric
items are covered by tests/rubric/test_submission_package.py and by the live
conversation tests.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
import yaml

STARTER = Path(__file__).resolve().parents[2] / "project" / "starter"
AGENT_PY = (STARTER / "agent.py").read_text()
DATASTORE_PY = (STARTER / "datastore.py").read_text()
SEARCH_AGENT_PY = (STARTER / "search_agent.py").read_text()
AGENT_PROMPT = (STARTER / "agent-prompt.txt").read_text()
SEARCH_PROMPT = (STARTER / "search-prompt.txt").read_text()
TOOLS_YAML = yaml.safe_load((STARTER / "tools.yaml").read_text())


def tree(source: str) -> ast.Module:
    return ast.parse(source)


def imports_from(source: str, module: str) -> set[str]:
    names = set()
    for node in ast.walk(tree(source)):
        if isinstance(node, ast.ImportFrom) and node.module == module:
            names.update(alias.name for alias in node.names)
    return names


def calls_named(source: str, name: str) -> list[ast.Call]:
    found = []
    for node in ast.walk(tree(source)):
        if isinstance(node, ast.Call):
            func = node.func
            if (isinstance(func, ast.Name) and func.id == name) or (
                isinstance(func, ast.Attribute) and func.attr == name
            ):
                found.append(node)
    return found


def assigned_call(source: str, target: str, func_name: str) -> ast.Call | None:
    for node in ast.walk(tree(source)):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == target for t in node.targets
        ):
            value = node.value
            if isinstance(value, ast.Call) and getattr(value.func, "id", None) == func_name:
                return value
    return None


def kwarg(call: ast.Call, name: str) -> ast.expr | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


def module_string(source: str, variable: str) -> str | None:
    for node in ast.walk(tree(source)):
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == variable for t in node.targets)
            and isinstance(node.value, ast.Constant)
        ):
            return node.value.value
    return None


def comment_above(source: str, marker: str) -> str:
    """The contiguous comment block directly above the line that starts with marker."""
    lines = source[: source.index(marker)].splitlines()
    block = []
    for line in reversed(lines):
        if not line.strip().startswith("#"):
            break
        block.append(line.strip().lstrip("#").strip())
    return " ".join(reversed(block))


def function_def(source: str, name: str) -> ast.FunctionDef:
    for node in ast.walk(tree(source)):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"function {name} not found")


# --- Root agent -------------------------------------------------------------


def test_root_agent_is_an_agent_object_created_in_agent_py():
    assert "Agent" in imports_from(AGENT_PY, "google.adk.agents")
    assert assigned_call(AGENT_PY, "root_agent", "Agent") is not None


def test_root_agent_name_and_description_suit_a_bird_shop_customer_service_agent():
    call = assigned_call(AGENT_PY, "root_agent", "Agent")
    name = ast.literal_eval(kwarg(call, "name"))
    description = ast.literal_eval(kwarg(call, "description"))
    assert re.fullmatch(r"[a-z_]+", name) and ("bird" in name or "betty" in name)
    assert "Betty's Bird Boutique" in description and "customer service" in description.lower()


def test_root_agent_instruction_reads_agent_prompt_txt():
    call = assigned_call(AGENT_PY, "root_agent", "Agent")
    assert getattr(kwarg(call, "instruction"), "id", None) == "instruction"
    assert '"agent-prompt.txt"' in AGENT_PY and "instruction = f.read()" in AGENT_PY


def test_root_agent_is_configured_with_database_datastore_and_web_search_tools(starter):
    names = [getattr(t, "name", getattr(t, "__name__", "")) for t in starter.agent.root_agent.tools]
    assert "get-product-price" in names
    assert "search_store_documents" in names
    assert "bird_web_search_agent" in names


def test_in_memory_session_service_is_imported_and_instantiated():
    assert "InMemorySessionService" in imports_from(AGENT_PY, "google.adk.sessions")
    assert assigned_call(AGENT_PY, "session_service", "InMemorySessionService") is not None


def test_a_gemini_model_is_specified_for_the_root_agent():
    model = module_string(AGENT_PY, "model")
    assert model and model.startswith("gemini-")
    call = assigned_call(AGENT_PY, "root_agent", "Agent")
    assert getattr(kwarg(call, "model"), "id", None) == "model"


def test_a_comment_justifies_the_root_model_selection():
    comment = comment_above(AGENT_PY, 'model = "')
    assert comment.startswith("Model choice") and len(comment) > 200
    assert "Benchmark" in comment and "MODEL_BENCHMARK.md" in comment


def test_model_comments_contain_measured_benchmark_results():
    assert "BENCHMARK_PENDING" not in AGENT_PY, "update the root model comment with benchmark results"
    assert "BENCHMARK_PENDING" not in SEARCH_AGENT_PY, "update the search model comment with benchmark results"
    assert (STARTER / "MODEL_BENCHMARK.md").exists()
    benchmark = (STARTER / "MODEL_BENCHMARK.md").read_text()
    for model in ("gemini-3.5-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"):
        assert f"`{model}`" in benchmark


def test_agent_prompt_defines_a_clear_persona():
    assert "# Persona" in AGENT_PROMPT and "You are the customer service assistant for Betty's Bird Boutique" in AGENT_PROMPT


def test_agent_prompt_explains_when_and_how_to_use_each_tool():
    tools_section = AGENT_PROMPT[AGENT_PROMPT.index("# Tools") :]
    assert "search_store_documents" in tools_section and "hours" in tools_section
    assert "get-product-price" in tools_section and "price" in tools_section
    assert "bird_web_search_agent" in tools_section and "trends" in tools_section


def test_agent_prompt_sets_boundaries_to_birds_and_store_operations():
    assert "Only discuss birds and Betty's Bird Boutique" in AGENT_PROMPT
    assert "politely decline" in AGENT_PROMPT


def test_agent_prompt_forbids_taking_orders():
    assert "# No orders" in AGENT_PROMPT and "cannot take orders" in AGENT_PROMPT


# --- MCP Toolbox --------------------------------------------------------------


def test_tools_yaml_source_has_a_descriptive_name_and_kind_mysql():
    (name, source), = TOOLS_YAML["sources"].items()
    assert "mysql" in name and "betty" in name
    assert source["kind"] == "mysql"


@pytest.mark.parametrize("field,variable", [("host", "MYSQL_HOST"), ("port", "MYSQL_PORT"), ("user", "MYSQL_USER"), ("password", "MYSQL_PASSWORD")])
def test_tools_yaml_source_reads_connection_settings_from_env_vars(field, variable):
    (source,) = TOOLS_YAML["sources"].values()
    assert re.fullmatch(r"\$\{" + variable + r"(:[^}]*)?\}", str(source[field]))


def test_tools_yaml_price_tool_has_name_kind_and_pricing_description():
    tool = TOOLS_YAML["tools"]["get-product-price"]
    assert tool["kind"] == "mysql-sql"
    assert tool["source"] in TOOLS_YAML["sources"]
    assert "price" in tool["description"].lower()


def test_tools_yaml_price_tool_has_one_described_string_parameter():
    (parameter,) = TOOLS_YAML["tools"]["get-product-price"]["parameters"]
    assert parameter["type"] == "string"
    assert parameter["name"] == "product_name" and len(parameter["description"]) > 20


def test_tools_yaml_statement_uses_like_with_wildcards_and_a_positional_parameter():
    statement = TOOLS_YAML["tools"]["get-product-price"]["statement"]
    assert re.search(r"FROM\s+products\b", statement, re.IGNORECASE)
    assert re.search(r"product_name\s+LIKE\s+CONCAT\('%',\s*\?,\s*'%'\)", statement, re.IGNORECASE)


def test_agent_imports_toolbox_sync_client_from_toolbox_core():
    assert "ToolboxSyncClient" in imports_from(AGENT_PY, "toolbox_core")


def test_toolbox_url_comes_from_env_with_the_required_default():
    assert 'os.environ.get("TOOLBOX_URL", "http://127.0.0.1:5000")' in AGENT_PY


def test_toolbox_sync_client_is_created_with_the_url_and_loads_the_price_tool(starter):
    starter.toolbox_client_cls.assert_called_once_with("http://127.0.0.1:5000")
    client = starter.toolbox_client_cls.return_value
    client.load_tool.assert_any_call("get-product-price")
    assert assigned_call(AGENT_PY, "db_client", "ToolboxSyncClient") is not None
    assert "db_client.load_tool(" in AGENT_PY


# --- Vertex AI Search datastore ------------------------------------------------


def test_datastore_uses_discoveryengine_v1_classes():
    assert re.search(r"from google\.cloud import discoveryengine_v1 as discoveryengine", DATASTORE_PY)
    assert calls_named(DATASTORE_PY, "SearchRequest")


def test_datastore_credits_and_explains_the_google_sample():
    assert "This is based on code provided by Google" in DATASTORE_PY
    assert "Changes from the Google sample" in DATASTORE_PY


def test_search_request_has_serving_config_query_and_content_search_spec():
    (call,) = calls_named(DATASTORE_PY, "SearchRequest")
    keywords = {k.arg for k in call.keywords}
    assert {"serving_config", "query", "content_search_spec"} <= keywords
    assert calls_named(DATASTORE_PY, "ContentSearchSpec")


def test_search_request_includes_additional_search_specifications():
    (call,) = calls_named(DATASTORE_PY, "SearchRequest")
    keywords = {k.arg for k in call.keywords}
    assert {"query_expansion_spec", "spell_correction_spec", "page_size"} <= keywords
    assert "SearchResultMode.CHUNKS" in DATASTORE_PY


def test_search_converts_results_to_a_list_of_strings():
    search = function_def(DATASTORE_PY, "search")
    assert ast.unparse(search.returns) == "list[str]"
    assert "for result in page_result.results" in DATASTORE_PY


def test_separate_tool_function_with_docstring_calls_search():
    tool = function_def(DATASTORE_PY, "search_store_documents")
    assert ast.get_docstring(tool) and "Args:" in ast.get_docstring(tool)
    assert [a.arg for a in tool.args.args] == ["search_query"]
    assert any(getattr(c.func, "id", None) == "search" for c in ast.walk(tool) if isinstance(c, ast.Call))


@pytest.mark.parametrize("variable", ["DATASTORE_PROJECT_ID", "DATASTORE_ENGINE_ID", "DATASTORE_LOCATION"])
def test_datastore_settings_come_from_env_vars_with_defaults(variable):
    assert re.search(r'os\.environ\.get\(\s*"' + variable + r'",\s*\S', DATASTORE_PY)


def test_agent_imports_the_datastore_tool_and_gives_it_to_the_root_agent(starter):
    assert "search_store_documents" in imports_from(AGENT_PY, "datastore") | imports_from(AGENT_PY, ".datastore") or "from .datastore import search_store_documents" in AGENT_PY
    assert starter.agent.search_store_documents in starter.agent.root_agent.tools


# --- Grounding with Google Search ----------------------------------------------


def test_search_agent_is_an_agent_with_search_name_and_description():
    call = assigned_call(SEARCH_AGENT_PY, "search_agent", "Agent")
    assert call is not None
    assert "search" in ast.literal_eval(kwarg(call, "name"))
    assert "Google Search" in ast.unparse(kwarg(call, "description"))


def test_search_agent_uses_google_search_from_google_adk_tools():
    assert "google_search" in imports_from(SEARCH_AGENT_PY, "google.adk.tools")
    call = assigned_call(SEARCH_AGENT_PY, "search_agent", "Agent")
    assert ast.unparse(kwarg(call, "tools")) == "[google_search]"


def test_search_agent_is_wrapped_in_an_agent_tool_used_by_the_root_agent(starter):
    assert assigned_call(SEARCH_AGENT_PY, "search_agent_tool", "AgentTool") is not None
    assert "from .search_agent import search_agent_tool" in AGENT_PY
    assert starter.search_agent.search_agent_tool in starter.agent.root_agent.tools


def test_search_agent_uses_a_current_gemini_model_with_a_justification_comment():
    model = module_string(SEARCH_AGENT_PY, "model")
    assert model and model.startswith("gemini-3")
    comment = comment_above(SEARCH_AGENT_PY, 'model = "')
    assert comment.startswith("Model choice") and "latency" in comment and "Benchmark" in comment


def test_search_prompt_is_appropriate_for_a_grounded_bird_search_agent():
    assert "Google Search" in SEARCH_PROMPT and "birds" in SEARCH_PROMPT
    assert len(SEARCH_PROMPT.split()) > 120


# --- General coding best practices ---------------------------------------------


def test_tools_live_in_separate_files_imported_into_agent_py():
    assert "from .datastore import search_store_documents" in AGENT_PY
    assert "from .search_agent import search_agent_tool" in AGENT_PY


def test_helpers_are_co_located_with_the_tools_that_use_them():
    function_def(DATASTORE_PY, "_result_to_string")
    function_def(SEARCH_AGENT_PY, "append_grounding_sources")


@pytest.mark.parametrize("source", [AGENT_PY, DATASTORE_PY, SEARCH_AGENT_PY], ids=["agent", "datastore", "search_agent"])
def test_names_follow_snake_case(source):
    for node in ast.walk(tree(source)):
        if isinstance(node, ast.FunctionDef):
            assert re.fullmatch(r"_?[a-z][a-z0-9_]*", node.name), node.name
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assert re.fullmatch(r"_?[a-z][a-z0-9_]*|[A-Z][A-Z0-9_]*", target.id), target.id


@pytest.mark.parametrize("source", [DATASTORE_PY, SEARCH_AGENT_PY], ids=["datastore", "search_agent"])
def test_public_functions_have_docstrings_and_files_have_comments(source):
    for node in ast.walk(tree(source)):
        if isinstance(node, ast.FunctionDef):
            assert ast.get_docstring(node), node.name
    assert sum(line.strip().startswith("#") for line in source.splitlines()) >= 5
