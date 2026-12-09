import asyncio
import pathlib
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types
import subprocess
import os
import json
import psutil
import time
from tools.BBC import get_JSONHeadline
from tools.fileHelper import validate_path, human_size, displaceFile, WORK_DIR, create_sqlite_db, query_sqlite
from tools.pages import pagedMan

app = Server("MCP_serv_I.py")

TOOL_JSON_PATH = './MCP_tools.json'

# Decorator-based tool registry
TOOLS = {}

def tool(name, description=""):
    """Decorator to register a tool handler."""
    def decorator(func):
        TOOLS[name] = {
            "handler": func,
            "description": description
        }
        return func
    return decorator

def load_tool_metadata_from_json(path: str):
    """Load tool metadata (schemas) from a JSON file."""
    with open(path, 'r') as f:
        data = json.load(f)
    return data["tools"]

tool_metadata = load_tool_metadata_from_json(TOOL_JSON_PATH)

@tool("add", "Add two numbers together")
def add(args):
    return args["a"] + args["b"]

@tool("manSearch", "Search for available man pages")
def man_search(args):
    topic = args.get("topic", "")
    if not topic:
        raise ValueError("topic is required")
    return subprocess.check_output(
        ["man", "-aw", "--wildcard", topic]
    ).decode("utf-8")

@tool("manPage", "Retrieves a man page in paginated blocks of approximately 200 lines")
def man_page(args):
    topic = args.get("topic", "")
    section = args.get("section", "")
    block = args.get("block", 1)
    if not topic:
        raise ValueError("topic is required")
    result = pagedMan(topic, section, block)
    return json.dumps(result)

@tool("BBC_Headlines", "BBC News headlines in xml rss feed")
def bbc_headlines(args):
    topic = args.get("topic", "")
    if not topic:
        topic = 'top_stories'
    return get_JSONHeadline(topic)

@tool("systemInfo", "Get system information")
def system_info(args):
    total_mem = psutil.virtual_memory().total
    info = {
        "platform": str(os.uname()),
        "memory": f"{total_mem / (1024**3):.2f} GB"
    }
    return json.dumps(info)

@tool("systemTime", "Get system time in UTC (date -u)")
def system_time(args):
    result = {
        "datestring": subprocess.check_output(['date', '-u']).decode("utf-8").strip(),
    }
    return json.dumps(result)

@tool("readFile", "Read the complete contents of a file and return the text")
def read_file(args):
    user_path = args.get("path", "")
    if not user_path:
        return ""
    try:
        resolved = validate_path(user_path)
        with open(resolved, 'r') as f:
            content = f.read()
        return content
    except Exception as e:
        return str(e)

@tool("listFiles", "List files in a directory within the working directory")
def list_files(args):
    user_path = args.get("path", ".")
    try:
        resolved = validate_path(user_path)
        items = []
        for entry in os.scandir(resolved):
            try:
                stat = entry.stat(follow_symlinks=False)
                items.append((stat.st_mtime, stat.st_size, entry))
            except Exception:
                pass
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
        return "\n".join(lines)
    except Exception as e:
        try:
            resolved = validate_path(user_path)
            output = subprocess.check_output(
                ["ls", "-lth", resolved], universal_newlines=True
            )
            return output
        except Exception as e2:
            return str(e2)

@tool("appendTextToFile", "Write (append) text content to a file")
def append_file(args):
    user_path = args.get("path", "")
    text = args.get("text", "")
    if not user_path:
        return ""
    try:
        resolved = validate_path(user_path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        with open(resolved, 'a') as f:
            f.write(text)
        return f"Appended to {user_path}"
    except Exception as e:
        return str(e)

@tool("safeDeleteFile", "Displace a file by rotating it to .1")
def delete_file(args):
    user_path = args.get("path", "")
    if not user_path:
        return ""
    try:
        resolved = validate_path(user_path)
        success = displaceFile(str(resolved))
        return f"Displaced {user_path}"
    except Exception as e:
        return str(e)

@tool("safeOverwriteFile", "Overwrites a file, automatically backs up any pre-existing")
def overwrite_file(args):
    user_path = args.get("path", "")
    text = args.get("text", "")
    if not user_path:
        return ""
    try:
        resolved = validate_path(user_path)
        resolved.parent.mkdir(parents=True, exist_ok=True)
        if pathlib.Path(str(resolved)).is_file():
            displaceFile(str(resolved))
        with open(resolved, 'w') as f:
            f.write(text)
        return f"backed up and wrote to new {user_path}"
    except Exception as e:
        return str(e)

@tool("create_sqlite_db", "Create a new SQLite database file")
def create_db(args):
    user_path = args.get("path", "")
    schema_sql = args.get("schema_sql", "")
    if not user_path:
        return "path is required"
    try:
        resolved = validate_path(user_path)
        result = create_sqlite_db(str(resolved), schema_sql)
        return result
    except Exception as e:
        return str(e)

@tool("query_sqlite", "Execute a SQL query against a SQLite database")
def query_db(args):
    user_path = args.get("path", "")
    query = args.get("query", "")
    params = args.get("params", [])
    if not user_path or not query:
        return "path and query are required"
    try:
        resolved = validate_path(user_path)
        result = query_sqlite(str(resolved), query, params)
        return result
    except Exception as e:
        return str(e)

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name=t["name"],
            description=t["description"],
            inputSchema=t["inputSchema"]
        )
        for t in tool_metadata
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name not in TOOLS:
        raise ValueError(f"Unknown tool: {name}")
    result = TOOLS[name]["handler"](arguments)
    return [types.TextContent(type="text", text=str(result))]

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())