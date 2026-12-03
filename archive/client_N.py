import asyncio
import contextlib
import json
import ollama
import sys
import argparse
import re
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MODEL = "gemma4:e2b"
SERVER_SCRIPT = "MCP_serv_L.py"

def mcp_tool_to_ollama(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.inputSchema,
        },
    }

def parse_args():
    parser = argparse.ArgumentParser(description='Ollama chat client with MCP tools')
    parser.add_argument('-i', '--interactive', action='store_true', help='Interactive chat loop')
    parser.add_argument('prompt', nargs='?', default=None, help='Prompt text')
    args = parser.parse_args()
    if not args.interactive and args.prompt is None:
        args.prompt = ''.join(sys.stdin.readlines())
    return args

async def call_mcp_tool(session, name, args) -> str:
    result = await session.call_tool(name, args)
    return result.content[0].text

@contextlib.asynccontextmanager
async def setup_mcp_session():
    server_params = StdioServerParameters(command="python3", args=[SERVER_SCRIPT])
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            ollama_tools = [mcp_tool_to_ollama(t) for t in tools_result.tools]
            print(f"[MCP] Tools available: {[t.name for t in tools_result.tools]}\n")
            yield session, ollama_tools

async def chat(user_message, messages, ollama_tools, session):
    """Process one chat exchange with multi-round tool calling. Returns updated messages."""
    messages.append({"role": "user", "content": user_message})
    print(f"User: {user_message}")

    while True:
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
                "tool_calls": msg.tool_calls,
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
        else:
            break  # No more tool calls

    messages.append({"role": "assistant", "content": msg.content})
    print(f"\nAssistant: {msg.content}")
    return messages

def save_messages(messages, filename):
    try:
        with open(filename, 'w') as f:
            json.dump(messages, f)
        print(f"[saved context to {filename}]")
    except Exception as e:
        print(f"[error saving to {filename}: {e}]")

def load_messages(filename):
    try:
        with open(filename, 'r') as f:
            messages = json.load(f)
        print(f"[loaded context from {filename} ({len(messages)} messages)]")
        return messages
    except Exception as e:
        print(f"[error loading from {filename}: {e}]")
        return None

async def interactive_session(session, ollama_tools):
    messages = []
    print("Interactive mode. Type '/end' to quit. Commands: /save, /load, /clear\n")
    while True:
        try:
            line = input()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        if re.match(r'^/end\s*$', line):
            print("Ending session.")
            break
        if not line.strip():
            continue

        # Handle local commands - skip sending to chat
        if line.startswith('/save'):
            parts = line.split(maxsplit=1)
            if len(parts) < 2:
                print("[error: /save requires a filename]")
            else:
                save_messages(messages, parts[1].strip())
            continue
        if line.startswith('/load'):
            parts = line.split(maxsplit=1)
            if len(parts) < 2:
                print("[error: /load requires a filename]")
            else:
                loaded = load_messages(parts[1].strip())
                if loaded is not None:
                    messages = loaded
            continue
        if line.startswith('/clear'):
            messages = []
            print("[context cleared]")
            continue

        messages = await chat(line, messages, ollama_tools, session)

async def main():
    args = parse_args()
    async with setup_mcp_session() as (session, ollama_tools):
        if args.interactive:
            await interactive_session(session, ollama_tools)
        else:
            messages = []
            await chat(args.prompt, messages, ollama_tools, session)

if __name__ == "__main__":
    asyncio.run(main())