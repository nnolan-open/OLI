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


def load_tools_from_file(path: str):
    """Load tool definitions from a JSON file."""
    with open(path, 'r') as f:
        data = json.load(f)
    return data["tools"]

tools_from_file = load_tools_from_file(TOOL_JSON_PATH)



@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name=t["name"],
            description=t["description"],
            inputSchema=t["inputSchema"]
        )
        for t in tools_from_file
    ]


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
        block = arguments.get("block", 1)
        if not topic:
            raise ValueError("topic is required")
        result = pagedMan(topic, section, block)
        return [types.TextContent(type="text", text=json.dumps(result))]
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
    elif name == "appendTextToFile":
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
    elif name == "safeDeleteFile":
        user_path = arguments.get("path", "")
        if not user_path:
            return [types.TextContent(type="text", text="")]
        try:
            resolved = validate_path(user_path)
            success = displaceFile(str(resolved))
            return [types.TextContent(type="text", text=f"Displaced {user_path}")]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    elif name == "safeOverwriteFile":
        user_path = arguments.get("path", "")
        text = arguments.get("text", "")
        if not user_path:
            return [types.TextContent(type="text", text="")]
        try:
            resolved = validate_path(user_path)
            # Ensure parent directories exist
            resolved.parent.mkdir(parents=True, exist_ok=True)
            if pathlib.Path(str(resolved)).is_file():
                displaceFile(str(resolved))
            with open(resolved, 'w') as f:
                f.write(text)
            return [types.TextContent(type="text", text=f"backed up and wrote to new {user_path}")]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    elif name == "create_sqlite_db":
        user_path = arguments.get("path", "")
        schema_sql = arguments.get("schema_sql", "")
        if not user_path:
            return [types.TextContent(type="text", text="path is required")]
        try:
            resolved = validate_path(user_path)
            result = create_sqlite_db(str(resolved), schema_sql)
            return [types.TextContent(type="text", text=result)]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    elif name == "query_sqlite":
        user_path = arguments.get("path", "")
        query = arguments.get("query", "")
        params = arguments.get("params", [])
        if not user_path or not query:
            return [types.TextContent(type="text", text="path and query are required")]
        try:
            resolved = validate_path(user_path)
            result = query_sqlite(str(resolved), query, params)
            return [types.TextContent(type="text", text=result)]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    else:
        raise ValueError(f"Unknown tool: {name}")


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
