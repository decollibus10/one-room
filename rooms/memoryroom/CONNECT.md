# Connect Claude, Cursor, and ChatGPT

Replace `HOST` with the pilot host. Locally that is `http://127.0.0.1:8765`.
Replace `TOKEN` with the invite token from the invite link (`/invite/TOKEN`).

The hosted MCP URL is `HOST/mcp`.
Tools: `memory_search`, `memory_propose`.
Each token only sees that pilot's notes.

If a connection fails, the client should show the server error text. If it shows nothing, open `HOST/api/status` with the same token and read the `message` or `error` field.

## Cursor

In the project or user MCP settings:

```json
{
  "mcpServers": {
    "oneroom-shared-memory": {
      "url": "HOST/mcp",
      "headers": {
        "Authorization": "Bearer TOKEN"
      }
    }
  }
}
```

Reload MCP. Ask the agent to search Shared Memory for `honey rye`, then propose a new sample note, then search again.

Local stdio option:

```json
{
  "mcpServers": {
    "oneroom-shared-memory": {
      "command": "python",
      "args": ["-m", "memoryroom", "mcp-stdio"],
      "env": {
        "ONEROOM_PILOT_TOKEN": "TOKEN",
        "ONEROOM_DATA_DIR": "data/memoryroom.sqlite"
      }
    }
  }
}
```

## Claude

Claude Desktop / Claude Code remote MCP:

```json
{
  "mcpServers": {
    "oneroom-shared-memory": {
      "type": "http",
      "url": "HOST/mcp",
      "headers": {
        "Authorization": "Bearer TOKEN"
      }
    }
  }
}
```

If the Claude app asks for OAuth instead of a header, use `HOST/mcp` as the connector URL. On the consent page, paste the invite token.

## ChatGPT

1. Use a ChatGPT plan that can add a custom MCP connector.
2. Connector URL: `HOST/mcp` (HTTPS once hosted).
3. If ChatGPT can send a header, set `Authorization: Bearer TOKEN`.
4. If ChatGPT starts OAuth, approve the consent page and paste the invite token.
5. Enable `memory_search` and `memory_propose`.
6. Ask ChatGPT to search for `honey rye`, then save a new sample note, then search again from a new chat.

ChatGPT cloud connectors cannot reach `127.0.0.1`. Local ChatGPT tests need the stdio path or a hosted HTTPS URL after Christian approves a deploy.
