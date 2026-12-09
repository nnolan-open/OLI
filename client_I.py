# client_I.py - Ollama chat client using httpx instead of ollama SDK
# Modified: Added /show and /model commands to interactive session
# /show queries /api/show/ for model info
# /model <name> changes the active model
# Neither adds to the context window
# Added: Tool call lines printed in blue

import asyncio
import json
import httpx
import sys
import argparse
import re
import contextlib
import os
import base64
import uuid

# Default config (kept as fallback if client_config.json is not found)
DEFAULT_CONFIG = {
    "model":  "gemma4:e2b",
    "server_script": "MCP_serv_I.py",
    "base_url": "http://localhost:11434",
    # Optional: https_ca_cert
    # Optional: auth_user / auth_pass
}

def load_config(path="client_config.json"):
    """Load JSON config; return defaults if file missing or invalid."""
    try:
        with open(path, "r") as f:
            cfg = json.load(f)
        return cfg
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"[config] Warning: {e}. Using defaults.")
        return {}

def merge_config(file_cfg):
    """Merge file config over defaults."""
    cfg = dict(DEFAULT_CONFIG)
    for k, v in file_cfg.items():
        cfg[k] = v
    return cfg

CONFIG = merge_config(load_config())
MODEL = CONFIG["model"]
SERVER_SCRIPT = CONFIG["server_script"]
OLLAMA_BASE_URL = CONFIG["base_url"]
HTTPS_CA_CERT = CONFIG.get("https_ca_cert")
AUTH_USER = CONFIG.get("auth_user")
AUTH_PASS = CONFIG.get("auth_pass")

# ANSI color codes
GRAY = "\033[90m"
BLUE = "\033[94m"
RESET = "\033[0m"

# Embedded MCP session logic (no external chat_support import)
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Import non-async helper functions from chat_support
from chat_support.context import save_messages, load_messages
from chat_support.tool_formats import mcp_tool_to_ollama_api_format

@contextlib.asynccontextmanager
async def setup_mcp_session(command="python3", script=SERVER_SCRIPT):
    """Start an MCP server session and yield the session plus Ollama-formatted tools."""
    server_params = StdioServerParameters(command=command, args=[script])
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_result = await session.list_tools()
            ollama_tools = [mcp_tool_to_ollama_api_format(t) for t in tools_result.tools]
            print(f"[MCP] Tools available: {[t.name for t in tools_result.tools]}\n")
            yield session, ollama_tools

async def call_mcp_tool(session, name, args) -> str:
    """Call an MCP tool and return its first text result."""
    result = await session.call_tool(name, args)
    return result.content[0].text

def encode_image(path):
    """Read an image file and return its base64-encoded string."""
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def parse_args():
    parser = argparse.ArgumentParser(description='Ollama chat client with MCP tools and streaming')
    parser.add_argument('-c', '--context', type=str, help='Context file')
    parser.add_argument('-t', '--think', action='store_true', default=False, help='Enable thinking')
    parser.add_argument('-m', '--model', type=str, default=None, help='Model name')
    parser.add_argument('-i', '--interactive', action='store_true', help='Interactive chat loop')
    parser.add_argument('prompt', nargs='?', default=None, help='Prompt text')
    args = parser.parse_args()
    if not args.interactive and args.prompt is None:
        args.prompt = ''.join(sys.stdin.readlines())
    return args

# Shared httpx client with explicit long timeout
HTTPX_TIMEOUT = httpx.Timeout(1200.0, connect=30.0)

async def chat(user_message, messages, ollama_tools, session, show_think, model_name, pending_image_b64=None):
    """Process one chat exchange with streaming and multi-round tool calling via httpx."""
    global MODEL
    # Build user message, optionally including image
    if pending_image_b64:
        messages.append({"role": "user", "content": user_message, "images": [pending_image_b64]})
    else:
        messages.append({"role": "user", "content": user_message})
    print(f"User: {user_message}")

    while True:
        request_body = {
            "model": model_name,
            "messages": messages,
            "tools": ollama_tools,
            "options": {"timeout": 120000},
            "stream": True,
        }

        full_content = ""
        full_think = ""
        tool_calls = []
        tool_call_id_tracking = []  # List to track all tool call IDs
        interrupted = False

        try:
            # Build httpx client with optional HTTPS CA and Basic Auth
            client_kwargs = {"timeout": HTTPX_TIMEOUT}
            if HTTPS_CA_CERT:
                client_kwargs["verify"] = HTTPS_CA_CERT
            if AUTH_USER is not None and AUTH_PASS is not None:
                client_kwargs["auth"] = (AUTH_USER, AUTH_PASS)

            async with httpx.AsyncClient(**client_kwargs) as client:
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
                                if tc_id not in tool_call_id_tracking:
                                    tool_call_id_tracking.append(tc_id)
                                    # If no id provided, generate one ourselves
                                    if not tc.get("id"):
                                        tc["id"] = f"call_{str(uuid.uuid4())[:8]}"
                                        tool_call_id_tracking.append(tc["id"])
                                    else:
                                        tool_call_id_tracking.append(tc["id"])
                                    tool_calls.append(tc)
        except (KeyboardInterrupt, asyncio.CancelledError):
            interrupted = True
            print("\n[Interrupted by user]")
            break
        except httpx.ReadTimeout:
            interrupted = True
            print("\n[timeout] Too long without receiving tokens.")
            break
        except httpx.HTTPStatusError as e:
            interrupted = True
            print(f"\n[HTTP {e.response.status_code}] {e.response.status_code} {e.response.reason_phrase}")
            # Show a snippet of the error body if available
            try:
                body = e.response.text[:200]
                if body:
                    print(f"[HTTP body snippet] {body}")
            except Exception:
                pass
            print(f"[exception] httpx.HTTPStatusError: {e}")
            break
        except Exception as e:
            interrupted = True
            print(f"\n[exception] {type(e).__name__}: {e}")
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
                print(f"{BLUE}[Ollama] Calling tool: {fn_name}({fn_args}){RESET}")
                tool_result = await call_mcp_tool(session, fn_name, fn_args)
                print(f"{BLUE}[MCP]    Result: {tool_result}{RESET}")
                # Include tool_call_id so Ollama matches this response to the original call
                messages.append({
                    "role": "tool",
                    "content": tool_result,
                    "tool_call_id": tc["id"],
                })
        else:
            # Either no tool calls, or was interrupted
            messages.append({
                "role": "assistant",
                "content": full_content,
                "thinking": full_think,
            })
            break
    if not show_think:
        print(f"\nAssistant: {full_content}")
    return messages

async def show_model_info(model_name):
    """Query Ollama's /api/show endpoint for model information.
    POST with JSON body {"model": "<name>"} as documented.
    """
    client_kwargs = {"timeout": HTTPX_TIMEOUT}
    if HTTPS_CA_CERT:
        client_kwargs["verify"] = HTTPS_CA_CERT
    if AUTH_USER is not None and AUTH_PASS is not None:
        client_kwargs["auth"] = (AUTH_USER, AUTH_PASS)

    async with httpx.AsyncClient(**client_kwargs) as client:
        try:
            response = await client.post(
                f"{OLLAMA_BASE_URL}/api/show",
                json={"model": model_name}
            )
            response.raise_for_status()
            data = response.json()

            print(f"\n[show] Model: {model_name}")
            print("-" * 40)

            # Display key fields from the show response
            if "model_info" in data:
                info = data["model_info"]
                param_count = info.get("general.parameter_count", "N/A")
                print(f"Parameters: {param_count}")

            if "description" in data:
                print(f"Description: {data['description']}")

            if "template" in data:
                template = data["template"]
                if len(template) > 200:
                    template = template[:200] + "..."
                print(f"Template: {template}")

            if "details" in data:
                details = data["details"]
                if "num_parameters" in details:
                    print(f"Num parameters: {details['num_parameters']}")

        except httpx.HTTPStatusError as e:
            print(f"[show] HTTP error {e.response.status_code}: {e}")
        except Exception as e:
            print(f"[show] Error: {e}")

async def interactive_session(session, ollama_tools, initial_think, messages):
    global MODEL
    show_think = initial_think
    pending_image_b64 = None
    print("Interactive mode. Type '/end' to quit.")
    print('Commands: /save, /load, /clear, /think, /show, /model <name>, /image <path>, """ (multiline)')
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
        if re.match(r'^/show\s*$', line):
            await show_model_info(MODEL)
            continue
        if line.startswith('/model'):
            parts = line.split(maxsplit=1)
            if len(parts) < 2:
                print("[error: /model requires a model name]")
            else:
                new_model = parts[1].strip()
                MODEL = new_model
                print(f"[model changed to: {MODEL}]")
            continue
        if line.startswith('/image'):
            parts = line.split(maxsplit=1)
            if len(parts) < 2:
                print("[error: /image requires a file path]")
            else:
                image_path = parts[1].strip()
                if not os.path.exists(image_path):
                    print(f"[error: file not found: {image_path}]")
                else:
                    try:
                        pending_image_b64 = encode_image(image_path)
                        print(f"[image attached: {image_path}]")
                    except Exception as e:
                        print(f"[error encoding image: {e}]")
                        pending_image_b64 = None
            continue
        if line.startswith('"""'):
            line = line[3:]
            multi_line = [line]
            while multi_line[-1] != '"""':
                multi_line.append(input())
            line = '\n'.join(multi_line[:-1])
        messages = await chat(line, messages, ollama_tools, session, show_think, MODEL, pending_image_b64)
        pending_image_b64 = None  # Reset after sending

async def main():
    global MODEL
    args = parse_args()

    # If model specified via CLI arg, use it
    if args.model:
        MODEL = args.model

    # Initialize messages list and load context if provided
    messages = []
    if args.context:
        loaded = load_messages(args.context)
        if loaded is not None:
            messages = loaded
    async with setup_mcp_session(script=SERVER_SCRIPT) as (session, ollama_tools):
        if args.interactive:
            await interactive_session(session, ollama_tools, args.think, messages)
        else:
            await chat(args.prompt, messages, ollama_tools, session, args.think, MODEL)
            # In non-interactive mode, save context after chat completes
            if args.context:
                save_messages(args.context, messages)

if __name__ == "__main__":
    asyncio.run(main())