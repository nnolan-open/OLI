''' client_updated_function.py '''
import asyncio
import ollama
import sys
import argparse
import re
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MyDebug = False
#MODEL = "gemma4:e2b"
MODEL = "gemma4:e2b"
SERVER_SCRIPT = "server_3.py"   # path to your MCP server

def mcp_tool_to_ollama(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.inputSchema,
        },
    }

async def call_mcp_tool(session, name, args) -> str:
    result = await session.call_tool(name, args)
    return result.content[0].text

async def chat(user_message, messages, ollama_tools, session):
    """Process one chat exchange. Returns updated messages list."""
    messages.append({"role": "user", "content": user_message})
    print(f"User: {user_message}")

    response = ollama.chat(
        model=MODEL,
        messages=messages,
        tools=ollama_tools,
        options={"timeout": 120_000},
    )

    msg = response.message

    if msg.tool_calls:
        messages.append({
            "role": "assistant",
            "content": str(re.escape(msg.content)),
            "tool_calls": msg.tool_calls
        })

        for tc in msg.tool_calls:
            fn = tc.function
            print(f"[Ollama] Calling tool: {fn.name}({fn.arguments})")
            tool_result = await call_mcp_tool(session, fn.name, fn.arguments)
            print(f"[MCP]    Result: {tool_result}")
            messages.append({
                "role": "tool",
                "content": tool_result,
            })

        response = ollama.chat(
            model=MODEL,
            messages=messages,
            tools=ollama_tools,
            options={"timeout": 120_000},
        )
        msg = response.message

    messages.append({"role": "assistant", "content": msg.content})
    print(f"\nAssistant: {msg.content}")

    return messages


async def interactive_session(session, ollama_tools):
    """Run interactive chat loop with /end exit."""
    messages = []
    print("Interactive mode. Type '/end' to quit.\n")

    while True:
        try:
            line = input()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        # Match '/end' command to exit without sending
        if re.match(r'^/end\s*$', line):
            print("Ending session.")
            break

        # Ignore empty lines, continue capturing
        if not line.strip():
            continue

        messages = await chat(line, messages, ollama_tools, session)

async def main():
    parser = argparse.ArgumentParser(description='Ollama chat client with MCP tools')
    parser.add_argument('-i', '--interactive', action='store_true',
                       help='Enable interactive chat loop')
    parser.add_argument('prompt', nargs='?', default=None,
                       help='Prompt text (non-interactive mode, or piped via stdin)')
    args = parser.parse_args()

    # If no prompt given, read from stdin
    if not args.interactive and args.prompt is None:
        args.prompt = ''.join(sys.stdin.readlines())

    server_params = StdioServerParameters(
        command="python3",
        args=[SERVER_SCRIPT],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # List tools once for the entire session
            tools_result = await session.list_tools()
            ollama_tools = [mcp_tool_to_ollama(t) for t in tools_result.tools]
            print(f"[MCP] Tools available: {[t.name for t in tools_result.tools]}\n")

            if args.interactive:
                await interactive_session(session, ollama_tools)
            else:
                messages = []
                await chat(args.prompt, messages, ollama_tools, session)

if __name__ == "__main__":
    asyncio.run(main())
"""**Key changes:**

1. **`-i`/`--interactive` flag**: Uses argparse (Python's standard option parser). When not set, behaves exactly as before (single prompt from stdin or argument).

2. **Interactive loop**: When `-i` is set, the script enters a loop reading one line at a time via `input()`. Each line is treated as a separate user message in the
ongoing conversation.

3. **`/end` exit**: Uses `re.match(r'^/end\s*$', line)` to detect the exit command. Any trailing whitespace is tolerated.

4. **Empty line handling**: Blank lines are silently ignored and the loop continues prompting.

5. **Conversation context**: The `messages` list is passed between chat calls so the model maintains conversation history. Tools are listed only once at session start         
rather than per exchange.

**Usage examples:**
```bash
# Single prompt (original behavior)
echo "Hello" | python3 client_updated_function.py
python3 client_updated_function.py "Your prompt here"

# Interactive mode
python3 client_updated_function.py -i
# Then type messages, and /end to quit
"""

