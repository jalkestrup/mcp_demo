# Agent Documentation

This document provides a comprehensive overview of the MCP (Model Context Protocol) demo project, including architecture, component coupling, data flow, and current limitations. 

IMPORTANT: Whenever new changes are done to the logic of any file, review and update this file accordingly.
LAST UPDATED: 2025-01-XX

## Project Overview

This project demonstrates an MCP server implementation for weather forecasts, integrated with OpenAI's Responses API for stateful conversations. The system includes Langfuse observability for tracing, with partial support for end-to-end trace context propagation between client and server.

## Architecture

### High-Level Flow

```
User Input (CLI)
    ↓
chat_cli.py (Client)
    ↓
OpenAI Responses API
    ├──→ Function Tools (favorite_animal) - Executed locally
    └──→ MCP Tools (get_weather_forecast) - Executed via HTTP
            ↓
        main.py (MCP Server)
            ↓
        Open-Meteo API (External)
```

### Transport Layer

- **MCP Server**: HTTP transport (`stateless_http=True`)
- **Server URL**: Exposed via ngrok for external access
- **Protocol**: FastMCP framework handling MCP protocol over HTTP

## Component Breakdown

### 1. `main.py` - MCP Server

**Purpose**: FastMCP server that provides weather forecast functionality via MCP protocol.

**Key Components**:
- `FastMCP` instance configured for HTTP transport
- `get_weather_forecast` tool function decorated with:
  - `@mcp.tool()` - FastMCP tool registration
  - `@with_otel_context_from_meta` - OpenTelemetry context restoration
  - `@observe(name="get_weather_forecast", as_type="tool")` - Langfuse tracing

**Functionality**:
- Accepts place names or lat/lon coordinates
- Geocodes locations using Open-Meteo Geocoding API
- Fetches weather forecasts from Open-Meteo Forecast API
- Returns structured weather data (temperature, precipitation, weather codes)

**Trace Context Handling**:
- Accepts `_meta: Optional[dict] = None` parameter
- Uses `@with_otel_context_from_meta` decorator to restore OpenTelemetry trace context
- When `_meta` contains trace context, it links server traces to client traces

**Current Status**: ✅ Server-side tracing infrastructure is ready, but `_meta` is not being received from client.

### 2. `chat_cli.py` - Interactive CLI Client

**Purpose**: Interactive command-line interface using OpenAI Responses API for stateful conversations.

**Key Components**:
- **Langfuse Client**: Initialized at module level (`langfuse = get_client()`)
- `create_and_process_response()` - Main response processing function
  - Decorated with `@observe(name="create_and_process_response", as_type="generation")` for Langfuse tracing
  - Handles OpenAI Responses API calls
  - Manually executes function tools (non-MCP tools)
  - Manages conversation state via `previous_response_id`
  - Stores entire response object in Langfuse metadata for debugging
  - Updates generation with usage details (token counts)

- `favorite_animal()` - Test function tool
  - Decorated with `@observe(as_type="tool")` for tracing
  - Returns "Penguin" after 2-second delay
  - Used to test non-MCP tool tracing

- **Session State Management**:
  - Generates unique `session_id` per CLI session using `uuid.uuid4()`
  - Uses `propagate_attributes(session_id=session_id)` context manager
  - Ensures all observations in a session share the same `session_id`
  - Enables filtering and aggregation by session in Langfuse

**Functionality**:
- Maintains conversation state using `previous_response_id` from Responses API
- Supports two types of tools:
  1. **Function tools** (e.g., `favorite_animal`): Executed locally by client
  2. **MCP tools** (e.g., `get_weather_forecast`): Executed by OpenAI via HTTP to MCP server

**Tool Execution Flow**:
1. Initial request to OpenAI with tools defined
2. Check response for function calls
3. Execute function tools locally (if any)
4. Send function call outputs back to OpenAI
5. Receive final response with text output

**Observability**:
- ✅ Function tools are traced (nested under `create_and_process_response`)
- ✅ Session ID propagated to all child observations via `propagate_attributes`
- ✅ Entire response object serialized and stored in metadata
- ✅ Token usage tracked and reported to Langfuse
- ❌ MCP tools: Trace context injection is **not implemented** (see limitations)

### 3. `serialize_utils.py` - Response Serialization Utilities

**Purpose**: Utilities for serializing response objects to JSON-serializable dictionaries for storage in Langfuse metadata.

**Key Functions**:
- `_serialize_value(value)` - Recursively serializes values (handles dicts, lists, objects, primitives)
- `_object_to_dict(obj)` - Converts objects to dictionaries by extracting non-private attributes
- `_serialize_response_output(response_output)` - Serializes response output items to a list of dicts

**Usage**:
- Used in `chat_cli.py` to serialize entire OpenAI response objects
- Ensures complex nested objects can be stored in Langfuse metadata
- Handles both dict and object formats gracefully

### 4. `otel_utils.py` - OpenTelemetry Utilities

**Purpose**: Utilities for propagating trace context between client and server via MCP's `_meta` field.

**Key Functions**:
- `extract_otel_context()` - Extracts current OpenTelemetry context as W3C Trace Context format
- `inject_otel_context_to_meta(meta)` - Injects trace context into `_meta` dict
- `restore_otel_context_from_meta(meta)` - Restores trace context from `_meta` dict
- `with_otel_context_from_meta` - Decorator that automatically restores context from `_meta` parameter

**Usage Pattern**:
```python
# Client side (NOT CURRENTLY IMPLEMENTED):
meta = inject_otel_context_to_meta()
# Inject meta into MCP tool call request

# Server side (IMPLEMENTED):
@with_otel_context_from_meta
@observe(name="tool_name", as_type="tool")
async def tool_function(..., _meta: Optional[dict] = None):
    # Context is automatically restored from _meta
    pass
```

## Data Flow

### Conversation Flow

1. **User Input** → `chat_cli()` receives user message
2. **Request Preparation** → Builds request with:
   - `model`: OpenAI model (default: "gpt-5")
   - `tools`: List of available tools (MCP + function tools)
   - `input`: User message
   - `previous_response_id`: (if continuing conversation)

3. **OpenAI Processing** → `create_and_process_response()`:
   - Sends request to OpenAI Responses API
   - Receives response with potential function calls
   - Executes function tools locally
   - Sends function outputs back if needed
   - Returns final response ID

4. **State Management** → Stores `response_id` for next turn

### MCP Tool Call Flow

1. **OpenAI Decides** → Model determines MCP tool is needed
2. **OpenAI Makes Request** → OpenAI directly calls MCP server via HTTP
   - **CRITICAL**: Client code does NOT intercept this request
   - OpenAI constructs the MCP protocol request
   - Request sent to `MCP_SERVER_URL + MCP_PATH`

3. **MCP Server Receives** → `main.py` receives tool call:
   - FastMCP routes to `get_weather_forecast`
   - `@with_otel_context_from_meta` attempts to restore context from `_meta`
   - `@observe` creates Langfuse span
   - Function executes (geocoding + weather fetch)

4. **Response Returns** → Weather data returned to OpenAI
5. **OpenAI Processes** → Model uses weather data in final response

### Function Tool Call Flow

1. **OpenAI Decides** → Model determines function tool is needed
2. **Response Contains Function Call** → `response.output` includes function call item
3. **Client Executes** → `create_and_process_response()`:
   - Extracts function name and arguments
   - Calls function from `tool_functions` dict
   - Function executes (e.g., `favorite_animal()`)
   - `@observe` decorator creates nested span
4. **Output Sent Back** → Function output sent to OpenAI as `function_call_output`
5. **Final Response** → OpenAI generates final text response

## Component Coupling

### Dependencies

```
chat_cli.py
├── openai (OpenAI SDK)
├── langfuse (Observability)
├── python-dotenv (Environment variables)
├── uuid (Session ID generation)
└── serialize_utils (Response serialization utilities)

main.py
├── fastmcp (MCP server framework)
├── httpx (HTTP client for external APIs)
├── langfuse (Observability)
└── otel_utils (Trace context restoration)

otel_utils.py
├── opentelemetry-api (Trace context extraction/injection)
└── opentelemetry-sdk (Trace context management)
```

### Environment Variables

**Required**:
- `OPENAI_API_KEY` - OpenAI API authentication
- `MCP_SERVER_URL` - Base URL for MCP server (ngrok URL)
- `MCP_PATH` - Path for MCP endpoint (default: "/mcp")

**Optional**:
- `OPENAI_MODEL` - Model to use (default: "gpt-5")
- `LANGFUSE_PUBLIC_KEY` - Langfuse public key
- `LANGFUSE_SECRET_KEY` - Langfuse secret key
- `LANGFUSE_BASE_URL` - Langfuse endpoint (default: cloud.langfuse.com)

## Current Limitations

### ⚠️ Critical Limitation: MCP Trace Context Propagation

**Problem**: End-to-end trace context propagation between client and MCP server is **not working**.

**Root Cause**: 
- With HTTP transport, OpenAI's Responses API makes MCP tool call requests **directly**
- The client code (`chat_cli.py`) does **not** intercept or control these requests
- The `_meta` field must be included in the MCP tool call request payload (not the tool definition)
- There is currently **no mechanism** to inject `_meta` into requests that OpenAI makes

**What's Missing**:
1. **Client Side**: No code to extract trace context and inject it into MCP tool calls
2. **Request Interception**: No way to intercept OpenAI's MCP requests to add `_meta`
3. **Tool Definition Limitation**: `_meta` cannot be included in tool definitions (causes 400 error)

**Current State**:
- ✅ Server-side infrastructure ready (`@with_otel_context_from_meta` decorator)
- ✅ OpenTelemetry utilities available (`otel_utils.py`)
- ❌ Client-side trace context injection not implemented
- ❌ No mechanism to pass `_meta` to MCP server

**Impact**:
- MCP server traces are created but are **not linked** to client traces
- Traces appear as separate, disconnected spans in Langfuse
- Cannot see end-to-end request flow from client → OpenAI → MCP server

### Comparison with Working Example

The Langfuse MCP tracing example uses a different architecture:

**Langfuse Example**:
- Uses **stdio transport** (not HTTP)
- Uses `TracedMCPServer` wrapper that **intercepts** MCP calls
- Wrapper can inject `_meta` before sending to server
- Client has **full control** over MCP protocol requests

**Our Architecture**:
- Uses **HTTP transport** (required for OpenAI Responses API)
- OpenAI makes MCP requests **directly** (no interception)
- Client has **no control** over MCP protocol requests
- Cannot inject `_meta` into requests

### Potential Solutions

1. **FastMCP Middleware/Hooks** (if available):
   - Check if FastMCP supports request interceptors for HTTP transport
   - Could inject `_meta` at the server level

2. **Proxy/Wrapper**:
   - Create HTTP proxy that intercepts requests
   - Extracts trace context from client
   - Injects `_meta` into MCP tool call requests

3. **Switch to stdio Transport**:
   - Use stdio transport with wrapper (like Langfuse example)
   - Requires different integration approach with OpenAI

4. **OpenAI API Enhancement**:
   - Request OpenAI to support trace context propagation in Responses API
   - May not be available

## Working Features

### ✅ Function Tool Tracing

Function tools (like `favorite_animal`) are properly traced:
- `@observe` decorator on function creates nested span
- Spans appear in Langfuse timeline
- Properly nested under `create_and_process_response` span

### ✅ Server-Side Tracing

MCP server tools are traced:
- `@observe` decorator creates spans
- Spans appear in Langfuse
- However, they are **not linked** to client traces

### ✅ Conversation State Management

Stateful conversations work correctly:
- `previous_response_id` maintains conversation context
- OpenAI automatically rebuilds conversation history
- No need to manually manage message history

### ✅ Session Tracking

Session state is properly managed:
- Unique `session_id` generated per CLI session
- `propagate_attributes` ensures all observations share the same `session_id`
- Enables filtering and aggregation by session in Langfuse
- All child observations (function tools, generations) inherit session context

### ✅ Response Metadata Storage

Complete response data is captured:
- Entire response object is serialized using `_serialize_value()`
- Stored in Langfuse generation metadata
- Provides full context for debugging and analysis

### ✅ Manual Function Tool Execution

Function tools are correctly executed:
- Client detects function calls in response
- Executes functions locally
- Sends outputs back to OpenAI
- Receives final response

## File Structure

```
mcp_demo/
├── main.py              # MCP server (FastMCP)
├── chat_cli.py          # Interactive CLI client
├── otel_utils.py        # OpenTelemetry utilities
├── serialize_utils.py   # Response serialization utilities
├── main_cli_test.py     # Original test client (legacy)
├── pyproject.toml       # Project dependencies (UV)
├── uv.lock              # Dependency lock file
├── README.md            # Basic setup instructions
└── .env                 # Environment variables (not in repo)
```

## Running the System

1. **Start MCP Server**:
   ```bash
   cd mcp_demo
   uv run python main.py
   ```

2. **Expose Server** (in separate terminal):
   ```bash
   ngrok http 8000
   ```

3. **Set Environment Variables**:
   - `MCP_SERVER_URL`: Use ngrok URL
   - `OPENAI_API_KEY`: Your OpenAI API key
   - Langfuse keys (optional, for tracing)

4. **Run CLI Client**:
   ```bash
   cd mcp_demo
   uv run python chat_cli.py
   ```

## Future Work

1. **Implement MCP Trace Context Propagation**:
   - Investigate FastMCP middleware/hooks
   - Or implement proxy/wrapper solution
   - Or switch to stdio transport with wrapper

2. **Streaming Support**:
   - Currently using non-streaming API calls
   - Could add streaming back for better UX

3. **Error Handling**:
   - Improve error handling for MCP tool failures
   - Better error messages for users

4. **Testing**:
   - Add unit tests for tool execution
   - Add integration tests for MCP calls
   - Test trace context propagation when implemented

