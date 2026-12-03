import asyncio
import pathlib
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types
import subprocess
import os
import time
import psutil
import json
from tools.BBC import get_JSONHeadline
from tools.fileHelper import displaceFile

app = Server("MCP_serv_X.py")

# =============================================================================
# Fake-chroot configuration
# =============================================================================
# Set this to any path (relative or absolute). It will be resolved to an
# absolute path once at startup. All file tools are restricted to this
# directory and its subdirectories.
WORK_DIR = pathlib.Path("./WorkSpace/").resolve()
WORK_DIR.mkdir(parents=True, exist_ok=True)


def validate_path(user_path: str, work_dir: pathlib.Path = None) -> pathlib.Path:
    """
    Validate and resolve a user-provided file path against the fake-chroot
    work directory.

    This function joins the user's path with the work directory, resolves
    it (handling symlinks, '..', and absolute paths), and verifies that the
    resulting path is still within the work directory.

    Args:
        user_path: The path provided by the user/tool caller. Can be relative
                  or absolute (absolute paths are joined to the work dir).
        work_dir:  Optional override for the work directory. Defaults to the
                  module-level WORK_DIR.

    Returns:
        The resolved, validated pathlib.Path within the work directory.

    Raises:
        ValueError: If the resolved path escapes the work directory.
    """
    if work_dir is None:
        work_dir = WORK_DIR

    if not user_path:
        return work_dir

    candidate = (work_dir / user_path).resolve()

    # Prefix check with trailing slash to avoid prefix collisions
    if not (str(candidate) == str(work_dir) or str(candidate).startswith(str(work_dir) + "/")):
        raise ValueError(f"Path escapes work directory: {user_path} -> {candidate}")

    return candidate


def load_tools_from_file(path):
    with open(path, 'r') as f:
        data = json.load(f)
    tools = []
    for t in data["tools"]:
        tools.append(types.Tool(
            name=t["name"],
            description=t["description"],
            inputSchema=t["inputSchema"]
        ))
    return tools

TOOL_JSON_PATH = './MCP_tools.json'
tools_from_file = load_tools_from_file(TOOL_JSON_PATH)

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return tools_from_file

def human_size(size_bytes):
    """Return human-readable file size (ls -h style)."""
    if size_bytes >= 1024**3:
        return f"{size_bytes / 1024**3:.1f}G"
    elif size_bytes >= 1024**2:
        return f"{size_bytes / 1024**2:.1f}M"
    elif size_bytes >= 1024:
        return f"{size_bytes / 1024:.1f}K"
    return str(size_bytes)

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "add":
        result = arguments["a"] + arguments["b"]
        return [types.TextContent(type="text", text=str(result))]
    elif name == "manSearch":
        topic = arguments["topic"]
        if not topic:
            raise ValueError("topic is required")
        output = subprocess.check_output(
            ["man", "-aw", "--wildcard", topic]
        ).decode("utf-8")
        return [types.TextContent(type="text", text=output)]
    elif name == "manPage":
        topic = arguments["topic"]
        section = arguments["section"]
        if not topic:
            raise ValueError("topic is required")
        output = subprocess.check_output(
            ["man", section, topic]
        ).decode("utf-8")
        return [types.TextContent(type="text", text=output)]
    elif name == "BBC_Headlines":
        topic = arguments["topic"]
        if not topic:
            topic = 'top_stories'
        output = get_JSONHeadline(topic)
        return [types.TextContent(type="text", text=output)]
    elif name == "systemInfo":
        total_mem = psutil.virtual_memory().total
        systemInfo = {
            "platform": str(os.uname()),
            "memory": f"{total_mem / (1024**3):.2f} GB"
        }
        print(str(systemInfo))
        return [types.TextContent(type="text", text=json.dumps(systemInfo))]
    elif name == "systemTime":
        systemTime = {
            "datestring": subprocess.check_output(['date', '-u']).decode("utf-8").strip(),
        }
        print(str(systemTime))
        return [types.TextContent(type="text", text=json.dumps(systemTime))]
    elif name == "readFile":
        user_path = arguments.get("path", "")
        if not user_path:
            return [types.TextContent(type="text", text="")]
        try:
            resolved = validate_path(user_path)
            with open(resolved, 'r') as f:
                content = f.read()
            return [types.TextContent(type="text", text=content)]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    elif name == "listFiles":
        user_path = arguments.get("path", ".")
        try:
            resolved = validate_path(user_path)
            # Collect entries with stat info
            items = []
            for entry in os.scandir(resolved):
                try:
                    stat = entry.stat(follow_symlinks=False)
                    items.append((stat.st_mtime, stat.st_size, entry))
                except Exception:
                    pass
            # Sort by modification time descending (newest first)
            items.sort(key=lambda x: x[0], reverse=True)
            lines = []
            for mtime, size, entry in items:
                if entry.is_dir(follow_symlinks=False):
                    typ = "d"
                elif entry.is_file(follow_symlinks=False):
                    typ = "f"
                elif entry.is_symlink():
                    typ = "l"
                else:
                    typ = "?"
                size_str = human_size(size)
                t = time.strftime("%b %d %H:%M", time.localtime(mtime))
                lines.append(f"{typ} {size_str:>8} {t} {entry.name}")
            return [types.TextContent(type="text", text="\n".join(lines))]
        except Exception as e:
            # Fallback to ls -lth
            try:
                resolved = validate_path(user_path)
                output = subprocess.check_output(
                    ["ls", "-lth", resolved], universal_newlines=True
                )
                return [types.TextContent(type="text", text=output)]
            except Exception as e2:
                return [types.TextContent(type="text", text=str(e2))]
    elif name == "writeTextToFile":
        user_path = arguments.get("path", "")
        text = arguments.get("text", "")
        if not user_path:
            return [types.TextContent(type="text", text="")]
        try:
            resolved = validate_path(user_path)
            # Ensure parent directories exist
            resolved.parent.mkdir(parents=True, exist_ok=True)
            with open(resolved, 'a') as f:
                f.write(text)
            return [types.TextContent(type="text", text=f"Appended to {user_path}")]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    elif name == "displaceFile":
        user_path = arguments.get("path", "")
        if not user_path:
            return [types.TextContent(type="text", text="")]
        try:
            resolved = validate_path(user_path)
            success = displaceFile(str(resolved))
            return [types.TextContent(type="text", text=f"Displaced {user_path}")]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    else:
        raise ValueError(f"Unknown tool: {name}")

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())
