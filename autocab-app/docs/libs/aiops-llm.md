---
name: aiops-llm
description: Call the NetMind OpenAI-compatible LLM gateway from Python through aiops-llm (chat, JSON answers, tool calling with Python functions or MCP servers, key rotation, thinking off). Use when a worker, script or agent needs an LLM completion, a JSON answer from a prompt, a tool-calling loop, or to give a model the tools of an MCP server.
metadata:
  library: aiops-llm
  version: "0.1.0"
---

# aiops-llm

## When to use

- A worker asks an LLM for a JSON answer (classify, extract, summarize) or free text.
- An agent runs a tool-calling loop with Python functions and/or the tools of MCP servers.
- Do not write a new client or use the openai SDK directly; use this library.

## Install

```sh
uv add aiops-llm            # chat, JSON, function tools
uv add 'aiops-llm[mcp]'     # + MCP servers as tools
```

## Required environment

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `LLM_BASE_URL` | yes |  | OpenAI-compatible gateway URL (.../aigw/ai/v1) |
| `LLM_API_KEYS` | yes |  | Comma-separated API keys, rotated per call (secret) |
| `LLM_MODEL` | no | `openai/gpt-oss-120b` | Default model |
| `LLM_TEMPERATURE` | no | `0.0` | Default temperature |
| `LLM_TOP_P` | no | `1.0` | Default top_p |
| `LLM_SEED` | no | `42` | Default seed |
| `LLM_MAX_TOKENS` | no | `8000` | Default max_tokens |
| `LLM_DISABLE_THINKING` | no | `true` | Send thinking-off extra_body per model family |
| `LLM_KEY_REST_S` | no | `60` | Rest time for a key after HTTP 429 |
| `LLM_TIMEOUT_S` | no | `180.0` | Request timeout in seconds |
| `LLM_CONNECT_RETRIES` | no | `2` | Retries on connection errors only |


MCP servers (optional, one alias per server, read by `McpServer.from_env("<ALIAS>")`):

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `LLM_MCP_<ALIAS>_URL` | yes |  | Streamable HTTP endpoint, usually `.../mcp` |
| `LLM_MCP_<ALIAS>_TOKEN` | no |  | Bearer token (secret) |
| `LLM_MCP_<ALIAS>_TIMEOUT_S` | no | `30` | Timeout per MCP request |
| `LLM_MCP_<ALIAS>_PREFIX` | no |  | Tool name prefix: `<prefix>__<tool>` |

Add the keys to the app's `configs/.env.example`. The library does not read `.env` files itself.

## Use

Ask for JSON (most worker tasks):

```python
from aiops_llm import Client, LlmEmptyContentError, LlmOutputError

with Client.from_env() as client:
    items = client.chat_json(
        "Classify each alarm. Answer a JSON array of {id, label}.",
        alarms_json,
        expect=list,  # dict or list; decides unwrap and salvage
        max_tokens=4000,
        timeout_s=60,  # this call only
    )
```

Free text or full control:

```python
from aiops_llm import ChatMessage

result = client.chat([ChatMessage.system("..."), ChatMessage.user("...")], seed=7)
result.content, result.finish_reason, result.usage, result.thinking_variant
```

Tool calling, low level (one turn; prefer `run_tools`):

```python
result = client.chat(messages, tools=toolset.to_openai())
result.tool_calls, result.as_message()
```

Your own tools (any typed function):

```python
from aiops_llm import ChatMessage, Toolset, run_tools, tool


@tool
def get_site(site_id: str) -> dict:
    """Return the site record for site_id."""
    return repo.get_site(site_id)


result = run_tools(client, [ChatMessage.user("Where is HNI0123?")], Toolset(get_site), max_steps=4)
result.final.content, result.steps, result.messages
```

Tools of an MCP server (Streamable HTTP, extra `aiops-llm[mcp]`):

```python
from aiops_llm.mcp import McpServer, McpToolset

with McpToolset(McpServer.from_env("NETBOX")) as netbox:  # LLM_MCP_NETBOX_*
    toolset = Toolset(get_site, netbox, exclude=["netbox__delete_device"])
    result = run_tools(client, messages, toolset)
```

`run_tools` sends tool failures (tool error, unknown tool, bad arguments) back to the model so it can correct itself; `on_tool_error="raise"` stops instead. An unreachable MCP server raises `LlmMcpError`. Use `include=`/`exclude=` to expose only the tools a task needs.

Reproducible answers across pods: pin the thinking-off variant and log the policy at startup.

```python
client = Client(Config.load(), thinking_pin=0)
logger.info("llm ready", extra={"event": "llm_ready", "thinking_policy": client.thinking_policy})
```

Pure helpers (no HTTP): `parse_response(raw)`, `extract_json(payload, expect=list)`, `salvage_each_element(payload)`.

## Layers

```
aiops_llm
  gateway/   key rotation, thinking-off variants     (internal)
  output/    JSON extraction and salvage
  chat/      Client: chat(), chat_json(), ping()      uses gateway, output
  tools/     Tool, Toolset, @tool, run_tools()         uses chat.models only
  mcp/       McpServer, McpToolset (extra [mcp])       uses tools.base only
```

Imports go one way (checked by `tests/test_architecture.py`). `chat` knows nothing about tools sources; `tools` knows nothing about HTTP or MCP; `mcp` is only another tool source.

## Behaviour to know

- Keys: `LLM_API_KEYS="k1,k2,k3"` rotate round-robin per request; a key that gets 429 rests `Retry-After` or `LLM_KEY_REST_S` seconds in this process.
- Thinking: with `LLM_DISABLE_THINKING=true` the client adds a thinking-off field per model prefix (`DEFAULT_THINKING_OFF`), steps to the next form on HTTP 400 and remembers the accepted one per process. Override the table with `Client(config, thinking_off={...})`.
- No retries on errors, no prompt or answer in logs: the orchestrator retries, the app decides what to store.

## Errors

- `LlmConnectionError`: network failure or timeout. Retry is safe.
- `LlmHTTPError`: unexpected status. Retry only when `.retryable` (429, 5xx); `.retry_after_s` holds the gateway hint.
- `LlmEmptyContentError`: 200 with empty content, usually thinking used all `max_tokens`. Retrying unchanged does not help.
- `LlmOutputError`: no JSON of the expected shape. `.salvaged` lists complete objects; re-ask only for missing ids.
- `LlmToolError`: `run_tools` hit `max_steps`, or a tool failed with `on_tool_error="raise"`.
- `LlmMcpError`: MCP server unreachable, timed out or broke the protocol. Retry the task later.
- `pydantic.ValidationError` / `ValueError`: invalid input, a caller bug. Do not retry.

## Testing code that uses it

```python
import httpx
from aiops_llm import Client

reply = {"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}]}
client = Client(config, transport=httpx.MockTransport(lambda req: httpx.Response(200, json=reply)))
```

## Observability

Spans `llm.chat`, `llm.ping`, `llm.tool`, `llm.mcp_connect`, `llm.mcp_list_tools`, `llm.mcp_call_tool` (attributes `gen_ai.request.model`, `gen_ai.usage.*`, `aiops.timeout_s`); one INFO `llm_chat_completed` per call, `llm_tool_called` per tool call (no arguments or results); metrics `aiops_llm_requests_total{operation,status}` and `aiops_llm_request_duration_seconds`.
