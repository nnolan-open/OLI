# client_C.py - Ollama chat client using externalized chat_support module
#             Added interrupt support during streaming.
#             Pressing Ctrl+C during "for chunk in response:" interrupts the
#             chat API call and returns to the input loop.
# previous itteration client_D3.py
# TODO: move new functions to external chat_support. cross fingers for C2


import asyncio
import json
import ollama
import sys
import argparse
import re

MODEL = "gemma4:e2b"
SERVER_SCRIPT = "MCP_serv_L.py"

# ANSI color codes
GRAY = "\033[90m"
RESET = "\033[0m"

# Import externalized support functions
from chat_support.mcp_session import setup_mcp_session, call_mcp_tool
from chat_support.context import save_messages, load_messages


def parse_args():
    parser = argparse.ArgumentParser(description='Ollama chat client with MCP tools and streaming')
    parser.add_argument('-i', '--interactive', action='store_true', help='Interactive chat loop')
    parser.add_argument('prompt', nargs='?', default=None, help='Prompt text')
    args = parser.parse_args()
    if not args.interactive and args.prompt is None:
        args.prompt = ''.join(sys.stdin.readlines())
    return args


def tool_call_identity(tc):
    """Create a unique identity string for a ToolCall (no index/id available)."""
    return f"{tc.function.name}:{tc.function.arguments}"


def tool_call_to_dict(tc):
    """Convert a ToolCall object to a JSON-serializable dict."""
    return {
        "function": {
            "name": tc.function.name,
            "arguments": tc.function.arguments,
        }
    }


async def chat(user_message, messages, ollama_tools, session, show_think):
    """Process one chat exchange with streaming and multi-round tool calling."""
    messages.append({"role": "user", "content": user_message})
    print(f"User: {user_message}")

    while True:
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            tools=ollama_tools,
            options={"timeout": 120_000},
            stream=True,
        )

        full_content = ""
        full_think = ""
        tool_calls = []
        tool_call_ids = set()
        interrupted = False

        try:
            for chunk in response:
                delta = chunk.message
                # Stream thinking tokens in gray
                if show_think and hasattr(delta, "thinking") and delta.thinking:
                    full_think += delta.thinking
                    print(GRAY + delta.thinking + RESET, end="", flush=True)
                # Stream content tokens normally
                if delta.content:
                    full_content += delta.content
                    print(delta.content, end="", flush=True)
                # Collect tool calls - dedup by function name + args
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        tc_attrs = vars(tc) if hasattr(tc, '__dict__') else {}
                        if not tool_call_ids:  # Debug: only log first batch
                            print(f"\n[DEBUG] ToolCall attrs: {list(tc_attrs.keys())}", file=sys.stderr)
                            print(f"[DEBUG] tc.function attrs: {vars(tc.function) if hasattr(tc.function, '__dict__') else {}}", file=sys.stderr)

                        tc_id = tool_call_identity(tc)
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
            # Convert ToolCall objects to dicts for JSON serialization
            tc_dicts = [tool_call_to_dict(tc) for tc in tool_calls]
            messages.append({
                "role": "assistant",
                "content": full_content,
                "thinking": full_think,
                "tool_calls": tc_dicts,
            })
            for tc in tool_calls:
                fn = tc.function
                print(f"[Ollama] Calling tool: {fn.name}({fn.arguments})")
                tool_result = await call_mcp_tool(session, fn.name, fn.arguments)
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
