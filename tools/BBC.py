import asyncio
import json
import xml.etree.ElementTree as ET
from tools.B_cached import cached_fetch

topics = {
    "top_stories": {
        "url": "https://feeds.bbci.co.uk/news/rss.xml",
        "filename": "top_stories.xml"
    },
    "World": {
        "url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "filename": "World.xml"
    },
    "UK": {
        "url": "https://feeds.bbci.co.uk/news/uk/rss.xml",
        "filename": "UK.xml"
    },
    "Business_General": {
        "url": "https://feeds.bbci.co.uk/news/business/rss.xml",
        "filename": "Business_General.xml"
    },
    "Business_Economy": {
        "url": "https://feeds.bbci.co.uk/news/business/economy/rss.xml",
        "filename": "Business_Economy.xml"
    },
    "Business_Companies": {
        "url": "https://feeds.bbci.co.uk/news/business/companies/rss.xml",
        "filename": "Business_Companies.xml"
    },
    "Politics": {
        "url": "https://feeds.bbci.co.uk/news/politics/rss.xml",
        "filename": "Politics.xml"
    },
    "Technology": {
        "url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "filename": "Technology.xml"
    },
    "Science_and_environment": {
        "url": "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml",
        "filename": "Science_and_environment.xml"
    },
    "Health": {
        "url": "https://feeds.bbci.co.uk/news/health/rss.xml",
        "filename": "Health.xml"
    },
    "Education": {
        "url": "https://feeds.bbci.co.uk/news/education/rss.xml",
        "filename": "Education.xml"
    },
    "Entertainment_and_arts": {
        "url": "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml",
        "filename": "Entertainment_and_arts.xml"
    }
}
BBCPath = 'data/BBC/'

def _run_async(coro):
    """
    Run an async coroutine, handling both cases:
    1. Called directly (no running event loop) - use asyncio.run()
    2. Called from within a running event loop (MCP server) - use a thread pool executor
       to run asyncio.run() in a separate thread
    """
    try:
        # Try to get the running loop
        asyncio.get_running_loop()
        # If we get here, we're inside a running event loop
        # Use a thread pool executor to run asyncio.run() in a separate thread
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as executor:
            future = executor.submit(asyncio.run, coro)
            return future.result()
    except RuntimeError:
        # No running event loop - use asyncio.run() directly
        return asyncio.run(coro)

def get_fullHeadline(topic):
    """Use topic to fetch (or read cached) BBC RSS and print the content."""
    if topic not in topics:
        print(f"Unknown topic: {topic}")
        return
    t = topics[topic]
    filename = BBCPath + t["filename"]
    url = t["url"]
    content = _run_async(cached_fetch(filename, url))
    return(content)

def get_JSONHeadline(topic):
    """Use topic to fetch (or read cached) BBC RSS and return as JSON."""
    if topic not in topics:
        print(f"Unknown topic: {topic}")
        return
    t = topics[topic]
    filename = BBCPath + t["filename"]
    url = t["url"]
    content = _run_async(cached_fetch(filename, url))
    root = ET.fromstring(content)
    items = root.find('channel').findall('item')
    headlineList = []
    for item in items:
        title_elem = item.find('title').text
        desc_elem = item.find('description').text
        headlineList.append({'title': title_elem,'description': desc_elem})
    Stories = json.dumps(headlineList,indent=2)
    return(Stories)