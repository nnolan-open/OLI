# 🚀 OLI - OLlama client I

An expanded MCP client/server system designed for an `ollama run`-like interactive experience with rich tooling. Originally based on [thecuriousarchitect09/python-mcp-demo](https://github.com/thecuriousarchitect09/python-mcp-demo).

## 🏆 Credits

This project would not exist without **[thecuriousarchitect09](https://github.com/thecuriousarchitect09)**'s original [python-mcp-demo](https://github.com/thecuriousarchitect09/python-mcp-demo). Their implementation is clean, well-structured, and *most importantly* an excellent learning resource. If you're new to MCP, **start with the original**. It teaches the core concepts beautifully.

Special thanks to their [YouTube tutorial](https://www.youtube.com/watch?v=npZSxa5GWbw) which made the initial implementation possible and demystified MCP server/client architecture.

## 🎯 What is OLI?

OLI is a fork that transforms the educational demo into a CLI driven context oriented interactive MCP workflow. While the original project emphasizes simplicity and education, OLI focuses on:

- Interactive chat sessions with Ollama models
- Expanded tooling capabilities
- Limited file handling and workspace management
- pipe support! | just echo or cat your prompt
- Real-world integrations (BBC News, more to come.)
- Image support with /image! (only on vision capable models)
- Planned proxy support for authenticated API access

## 📂 Project Structure

```
OLI/
├── client_I.py           # Rewritten MCP client with Ollama bridge
├── MCP_serv_I.py         # Expanded MCP server
├── MCP_tools.json        # External MCP tool definitions
├── tools/                # MCP tool space
├── requirements.txt      # Python dependencies
├── changelog.txt         # Detailed change log
├── chat_support/         # Chat-related utilities and helper funcions
├── archive/              # Historical versions and references
├── data/                 # Persistent data storage for tools. Model shouldn't access directly
└── WorkSpace/            # Active working directory for file operations
```

## 🔧 Installation

```bash
pip install -r requirements.txt
```

## ▶️ Running

```bash
# interactive mode (add -t for think streaming, or just use /think)
python client_I.py -i
# cat a file to it and save it to an existing context.json. -t to stream think tokens
# fix for touch in-coming. 
touch context.json
cat prompt.txt | python client_I.py -c context.json
```

## 🛠 Available Tools

All file handling in './WorkSpace' presented as './' to the agent '..' not allowed.
OLI expands on the original toolset:

- **add(a, b)** - Add two numbers (kept from demo)
- **BBC headlines** - Fetch news headlines by topic
- **manSearch** - search for man pages on a topic
- **manPage** - view a man page
- **systemInfo** - some basic system info 
- **systemTime** - System time in UTC for time context tasks
- **listFiles** - list files with type, size and time within WorkSpace directory. 
- **readFile** - read files in the WorkSpace directory 
- **appendToTextFile** - write files in the WorkSpace directory
- **safeDeleteFile** - safer alternative to deleting. log-rotate style.
- **create_sqlite_db** - Create a new SQLite database file with optional schema SQL
- **query_sqlite** - Execute SQL queries against a SQLite database file (SELECT returns JSON rows, others return affected row count)
- *(More tools to come)*

## 🔜 Planned Features

- **Proxy support**: OLI aims to work with Ollama instances behind proxies that require HTTP Auth headers (not yet tested)
- Expanded tool library
- Persistent chat history
- Multi-model support

## 🔄 Relationship to Original

| Aspect | Original Demo | OLI |
|--------|---------------|-----|
| Focus | Education & simplicity | Interactive production use |
| Complexity | Minimal | Expanded tooling |
| Learning curve | Ideal for beginners | More advanced |
| File handling | None | WorkSpace directory support |
| External integrations | None | BBC News (for now) |

## 📚 References

- [MCP Documentation](https://modelcontextprotocol.io)
- [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Ollama Documentation](https://ollama.com/docs)
- [Original Project](https://github.com/thecuriousarchitect09/python-mcp-demo)

## ⭐ Next Steps

This is an ongoing project. Contributions, tool suggestions, and feedback are welcome. Check `changelog.txt` for detailed changes made in this fork.
