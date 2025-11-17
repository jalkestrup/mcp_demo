import os
import json
import time
import uuid
from dotenv import load_dotenv
from openai import OpenAI
from langfuse import observe, propagate_attributes, get_client

from serialize_utils import _serialize_response_output, _serialize_value

load_dotenv()
MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "https://c9c2e2967d13.ngrok-free.app")
MCP_PATH = os.getenv("MCP_PATH", "/mcp")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY")
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY")
# Default to local Langfuse instance if not specified
# Langfuse SDK uses LANGFUSE_HOST or LANGFUSE_BASE_URL environment variable
if not os.getenv("LANGFUSE_HOST") and not os.getenv("LANGFUSE_BASE_URL"):
    os.environ["LANGFUSE_HOST"] = "http://localhost:3000"

# Initialize Langfuse client at module level
langfuse = get_client()


@observe(as_type="tool")
def favorite_animal() -> str:
    """Returns my favorite animal. Has a 2-second delay for testing."""
    time.sleep(2)
    return "Penguin"


# Global session storage for conversation state
_session_db = {"previous_response_id": None}


@observe(name="create_and_process_response", as_type="generation")
def create_and_process_response(client, request_params, tool_functions):
    """
    Create and process a response, handling function (tool) calls automatically.

    - Keeps robust attribute handling for dict/object responses (like original version)
    - Uses `previous_response_id` for stateful continuity
    - Still uses the SDK helper `response.output_text`
    """
    # Include previous response ID for continuity if available
    prev_id = _session_db.get("previous_response_id")
    if prev_id:
        request_params["previous_response_id"] = prev_id

    # 1️⃣ Create initial response
    response = client.responses.create(**request_params)
    response_id = getattr(response, "id", None)

    # --- Detect and execute function (tool) calls ---
    function_call_outputs = []
    response_output = getattr(response, "output", None)
    if response_output:
        for item in response_output:
            item_type = getattr(item, "type", None)
            if item_type == "function_call":
                fn_name = getattr(item, "name", None)
                arguments_str = getattr(item, "arguments", None)
                call_id = getattr(item, "call_id", None)

                args = json.loads(arguments_str) if arguments_str else {}

                # Execute the tool function
                if fn_name in tool_functions:
                    result = tool_functions[fn_name](**args)
                    function_call_outputs.append(
                        {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": (
                                json.dumps(result)
                                if isinstance(result, (dict, list))
                                else str(result)
                            ),
                        }
                    )

    # If tool calls were made, generate a new response with the function call outputs
    # This has to be done manually as per OpenAI example https://platform.openai.com/docs/guides/function-calling?api-mode=responses
    if function_call_outputs:
        response = client.responses.create(
            model=request_params["model"],
            tools=request_params["tools"],
            previous_response_id=response_id,
            input=function_call_outputs,
        )
        response_id = getattr(response, "id", None)

    # --- Extract output text (use SDK helper, fallback safe) ---
    output_text = getattr(response, "output_text", None) or ""

    # --- Langfuse tracing ---
    # Serialize the entire response object for metadata
    response_serialized = _serialize_value(response)

    usage = getattr(response, "usage", None)
    usage_details = None
    if usage:
        usage_details = {
            "input_tokens": getattr(usage, "input_tokens", 0),
            "output_tokens": getattr(usage, "output_tokens", 0),
            "total_tokens": getattr(usage, "total_tokens", 0),
        }

    model = getattr(response, "model", None) or request_params.get("model")

    langfuse.update_current_generation(
        input=request_params.get("input", request_params),
        output=output_text,
        model=model,
        metadata={
            "response_id": response_id,
            "response": response_serialized,  # Store entire response object
        },
        usage_details=usage_details,
    )

    # Store for continuity
    _session_db["previous_response_id"] = response_id

    return output_text


def chat_cli():
    """Interactive CLI chat session using OpenAI Responses API with stateful conversations."""
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    # Generate a unique session ID for this CLI session
    session_id = str(uuid.uuid4())

    server_url = f"{MCP_SERVER_URL.rstrip('/')}{MCP_PATH}/"

    # MCP tool for weather forecasts
    # Trace context will be injected dynamically in create_and_process_response
    mcp_weather = {
        "type": "mcp",
        "server_label": "weather_server",
        "server_url": server_url,
        "allowed_tools": ["get_weather_forecast"],
        "require_approval": "never",
    }

    # Simple function tool that returns favorite animal (for testing tracing)
    tool_favorite_animal = {
        "type": "function",
        "name": "favorite_animal",
        "function": {
            "name": "favorite_animal",
            "description": "Returns my favorite animal. Use this when asked about favorite animals.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    }

    # Map function names to executable functions
    tool_functions = {
        "favorite_animal": favorite_animal,
    }

    # Initialize session db
    _session_db["previous_response_id"] = None

    print("=" * 60)
    print("Weather Chat CLI - Powered by OpenAI Responses API")
    print("Type 'exit' or 'quit' to end the session")
    print("=" * 60)
    print()

    while True:
        try:
            # Get user input
            user_input = input("You: ").strip()

            # Check for exit commands
            if user_input.lower() in ["exit", "quit", "q"]:
                print("\nGoodbye!")
                break

            if not user_input:
                continue

            # Prepare the request parameters
            request_params = {
                "model": OPENAI_MODEL,
                "tools": [mcp_weather, tool_favorite_animal],
                "input": user_input,
            }

            # Make the API call with session tracking
            # Propagate session_id to all child observations
            print("\nAssistant: ", end="", flush=True)

            with propagate_attributes(session_id=session_id):
                # Get the output text from the LLM call
                # Function handles previous_response_id from global _session_db internally
                output_text = create_and_process_response(
                    client, request_params, tool_functions
                )

            # Print the output text
            if output_text:
                print(output_text)

            print()  # Extra newline for spacing

        except KeyboardInterrupt:
            print("\n\nInterrupted. Goodbye!")
            break
        except Exception as e:
            print(f"\nError: {e}")
            print("Please try again.\n")


if __name__ == "__main__":
    try:
        chat_cli()
    finally:
        # Flush Langfuse events in short-lived applications
        langfuse.flush()
