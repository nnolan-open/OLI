def mcp_tool_to_ollama(tool) -> dict:
    """Convert MCP tool definition to Ollama function-calling format."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.inputSchema,
        },
    }

def mcp_tool_to_ollama_api_format(tool) -> dict:
    """Convert MCP tool definition to Ollama function-calling format."""
    return {
    "type": "function",
    "function": {
        "name": tool.name,
        "description": tool.description,
        "parameters": tool.inputSchema,
        },
    }

