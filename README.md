# mcp_demo

MCP Server which connects to a weather open API.

## Prerequisites

- Install UV: https://github.com/astral-sh/uv
- Install Docker and Docker Compose
- Install ngrok: https://ngrok.com/
- Install Node.js (for MCP Inspector, optional)

## Setup

1. **Install dependencies:**
   ```bash
   uv sync
   ```

2. **Start Langfuse (local instance):**
   ```bash
   # From the repository root
   docker compose up -d
   ```
   Wait for the `langfuse-web-1` container to log "Ready" (about 2-3 minutes).
   Then open http://localhost:3000 in your browser to set up your account and get API keys.

3. **Configure environment variables:**
   Copy `.env.example` to `.env` and fill in your values:
   ```bash
   cp .env.example .env
   ```
   - `OPENAI_API_KEY`: Your OpenAI API key
   - `MCP_SERVER_URL`: Your ngrok URL (see step 4)
   - `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`: Get these from http://localhost:3000

4. **Start the MCP server:**
   ```bash
   cd mcp_demo
   uv run python main.py
   ```

5. **Expose MCP server with ngrok (in a separate terminal):**
   ```bash
   ngrok http 8000
   ```
   Copy the ngrok URL and update `MCP_SERVER_URL` in your `.env` file.

6. **Run the CLI chat:**
   ```bash
   cd mcp_demo
   uv run python chat_cli.py
   ```

## Using MCP Inspector

MCP Inspector lets you inspect and test your MCP server locally. It connects directly to your local server while ngrok exposes the same server publicly for OpenAI SDK. Both can run simultaneously.

### Installation

MCP Inspector requires Node.js. Install it globally or run it with npx:

```bash
# Using npx (no installation needed)
npx @modelcontextprotocol/inspector@latest

# Or install globally
npm install -g @modelcontextprotocol/inspector
```

### Setup and Connection

1. **Start your MCP server** (if not already running):
   ```bash
   cd mcp_demo
   uv run python main.py
   ```

2. **Start ngrok** (in a separate terminal, for OpenAI SDK access):
   ```bash
   ngrok http 8000
   ```

3. **Launch MCP Inspector** (in another terminal):
   ```bash
   npx @modelcontextprotocol/inspector@latest
   ```
   The terminal will display a URL (usually `http://localhost:6274`).

4. **Open MCP Inspector in your browser:**
   - Open the URL shown in the terminal (e.g., `http://localhost:6274`)

5. **Connect to your MCP server:**
   - In the MCP Inspector UI, select **HTTP** transport
   - Enter server URL: `http://localhost:8000/mcp`
   - Click "Connect"

### Viewing Traffic

**Note:** MCP Inspector and OpenAI SDK make separate connections to your server:

- **MCP Inspector** only shows traffic from its own connections (when you test tools through the Inspector UI)
- **MCP Inspector will NOT show** requests that OpenAI makes via ngrok
- To see OpenAI's requests:
  - **ngrok Traffic Inspector**: Visit `http://localhost:4040` to see all HTTP traffic through ngrok
  - **Server logs**: Check your MCP server console output for all incoming requests

## Langfuse Local Instance

The project uses a local Langfuse instance running via Docker Compose. The Langfuse UI is available at http://localhost:3000.

To stop Langfuse:
```bash
docker compose down
```

To view logs:
```bash
docker compose logs -f
``` 