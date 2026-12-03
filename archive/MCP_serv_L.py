import asyncio
import re
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types
import sys
import subprocess
import os
import psutil
import requests
import json
from tools.BBC import get_JSONHeadline

app = Server("MCP_serv.py")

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
            topic='top_stories'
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
            "datestring": subprocess.check_output(['date','-u']).decode("utf-8").strip(),
        }
        print(str(systemTime))
        return [types.TextContent(type="text", text=json.dumps(systemTime))]
    elif name == "readFile":
        path = arguments.get("path", "")
        if not path:
            return [types.TextContent(type="text", text="")]
        if re.search(r'\.\./', path):
            return [types.TextContent(type="text", text="")]
        try:
            with open(path, 'r') as f:
                content = f.read()
            return [types.TextContent(type="text", text=content)]
        except Exception:
            return [types.TextContent(type="text", text="")]
    elif name == "listFiles":
        path = arguments.get("path", ".")
        if re.search(r'\.\./', path):
            return [types.TextContent(type="text", text="")]
        try:
            files = os.listdir(path)
            return [types.TextContent(type="text", text="\n".join(files))]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    elif name == "writeTextToFile":
        path = arguments.get("path", "")
        text = arguments.get("text", "")
        if not path:
            return [types.TextContent(type="text", text="")]
        if re.search(r'\.\./', path):
            return [types.TextContent(type="text", text="")]
        try:
            with open(path, 'a') as f:
                f.write(text)
            return [types.TextContent(type="text", text="Appended to " + path)]
        except Exception as e:
            return [types.TextContent(type="text", text=str(e))]
    else:
        raise ValueError(f"Unknown tool: {name}")

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())
