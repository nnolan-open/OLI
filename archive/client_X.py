# client_C_modified2.py - Ollama chat client using httpx instead of ollama SDK
#             Uses direct HTTP calls to Ollama API for more control.
#             Fixed: set httpx client timeout explicitly to avoid ReadTimeout
#             during long streaming or tool-calling responses.
#             Embeds MCP session and tool-format code (no external imports).
#             Pressing Ctrl+C during "for chunk in response:" interrupts the
#             chat API call and returns to the input loop.

import asyncio
import json
import httpx
import sys
import argparse
import re
import contextlib

MODEL = "gemma4:e2b"
SERVER_SCRIPT = "MCP_serv_L.py"
OLLAMA_BASE_URL = "http://localhost:11434"

# ANSI color codes
GRAY = "\033[90m"
RESET = "\033[0m"

# Embedded MCP session logic (no external chat_support import)
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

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

@contextlib.asynccontextmanager
async def setup_mcp_session(command="python3", script=SERVER_SCRIPT):
    """Start an MCP server session and yield the session plus Ollama-formatted tools."""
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

def save_messages(messages, filename):
    with open(filename, "w") as f:
        json.dump(messages, f, indent=2)
    print(f"[saved to {filename}]")

def load_messages(filename):
    try:
        with open(filename, "r") as f:
            return json.load(f)
    except Exception as e:
        print(f"[error loading {filename}: {e}]")
        return None

def parse_args():
    parser = argparse.ArgumentParser(description='Ollama chat client with MCP tools and streaming')
    parser.add_argument('-i', '--interactive', action='store_true', help='Interactive chat loop')
    parser.add_argument('prompt', nargs='?', default=None, help='Prompt text')
    args = parser.parse_args()
    if not args.interactive and args.prompt is None:
        args.prompt = ''.join(sys.stdin.readlines())
    return args

# Shared httpx client with explicit long timeout
# ReadTimeout was firing after 5s on streaming; Ollama tool-calling takes longer.
HTTPX_TIMEOUT = httpx.Timeout(900.0, connect=30.0)

async def chat(user_message, messages, ollama_tools, session, show_think):
    """Process one chat exchange with streaming and multi-round tool calling via httpx."""
    messages.append({"role": "user", "content": user_message})
    print(f"User: {user_message}")

    while True:
        request_body = {
            "model": MODEL,
            "messages": messages,
            "tools": ollama_tools,
            "options": {"timeout": 120000},
            "stream": True,
        }

        full_content = ""
        full_think = ""
        tool_calls = []
        tool_call_ids = set()
        interrupted = False

        try:
            # Pass the explicit timeout to the client
            async with httpx.AsyncClient(timeout=HTTPX_TIMEOUT) as client:
                async with client.stream("POST", f"{OLLAMA_BASE_URL}/api/chat", json=request_body) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        msg = chunk.get("message", {})

                        # Stream thinking tokens in gray
                        if show_think and msg.get("thinking"):
                            full_think += msg["thinking"]
                            print(GRAY + msg["thinking"] + RESET, end="", flush=True)

                        # Stream content tokens normally
                        if msg.get("content"):
                            full_content += msg["content"]
                            print(msg["content"], end="", flush=True)

                        # Collect tool calls - dedup by function name + args
                        if msg.get("tool_calls"):
                            for tc in msg["tool_calls"]:
                                fn_name = tc.get("function", {}).get("name", "")
                                fn_args = tc.get("function", {}).get("arguments", "")
                                tc_id = f"{fn_name}:{fn_args}"
                                if tc_id not in tool_call_ids:
                                    tool_call_ids.add(tc_id)
                                    tool_calls.append(tc)
        except KeyboardInterrupt:
            interrupted = True
            print("\n[Interrupted by user]")
            break

        if not interrupted:
            print()  # New line after streaming completes

        if not interrupted and tool_calls:
            messages.append({
                "role": "assistant",
                "content": full_content,
                "thinking": full_think,
                "tool_calls": tool_calls,
            })
            for tc in tool_calls:
                fn = tc.get("function", {})
                fn_name = fn.get("name", "")
                fn_args = fn.get("arguments", "")
                print(f"[Ollama] Calling tool: {fn_name}({fn_args})")
                tool_result = await call_mcp_tool(session, fn_name, fn_args)
                print(f"[MCP]    Result: {tool_result}")
                messages.append({
                    "role": "tool",
                    "content": tool_result,
                })
        else:
            # Either no tool calls, or was interrupted
            messages.append({
                "role": "assistant",
                "content": full_content,
                "thinking": full_think,
            })
            break

    print(f"\nAssistant: {full_content}")
    return messages

async def interactive_session(session, ollama_tools):
    messages = []
    show_think = False
    print("Interactive mode. Type '/end' to quit.")
    print('Commands: /save, /load, /clear, /think (toggle thinking stream), """ (multiline)')
    print("Press Ctrl+C during streaming to interrupt and return to input.\n")
    while True:
        try:
            print('> ', end='')
            line = input()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        if re.match(r'^/end\s*$', line):
            print("Ending session.")
            break
        if not line.strip():
            continue

        # Handle local commands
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
        if re.match(r'^/think\s*$', line):
            show_think = not show_think
            print(f"[think stream: {'on' if show_think else 'off'}]")
            continue
        if line.startswith('"""'):
            line = line[3:]
            multi_line = [line]
            while multi_line[-1] != '"""':
                multi_line.append(input())
            line = '\n'.join(multi_line[:-1])
        messages = await chat(line, messages, ollama_tools, session, show_think)

async def main():
    args = parse_args()
    async with setup_mcp_session(script=SERVER_SCRIPT) as (session, ollama_tools):
        if args.interactive:
            await interactive_session(session, ollama_tools)
        else:
            messages = []
            await chat(args.prompt, messages, ollama_tools, session, False)

if __name__ == "__main__":
    asyncio.run(main())
