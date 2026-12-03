import contextlib
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

@contextlib.asynccontextmanager
async def setup_mcp_session(command="python3", script="MCP_serv_L.py"):
    """Start an MCP server session and yield the session plus Ollama-formatted tools."""
    from .tool_formats import mcp_tool_to_ollama

    server_params = StdioServerParameters(command=command, args=[script])
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            ollama_tools = [mcp_tool_to_ollama(t) for t in tools_result.tools]
            print(f"[MCP] Tools available: {[t.name for t in tools_result.tools]}\n")
            yield session, ollama_tools

async def call_mcp_tool(session, name, args) -> str:
    """Call an MCP tool and return its first text result."""
    result = await session.call_tool(name, args)
    return result.content[0].text
