"""Crank's built-in tools.

Each tool is a plain Python function plus a JSON schema the model sees.
To add or replace a tool, write a function and register it in TOOLS.
"""

import json
import os
import urllib.parse
import urllib.request


def write_file(filename, content):
    """Write `content` to `filename`, relative to the current directory."""
    path = os.path.abspath(filename)
    # Keep the agent inside the directory Crank was started from.
    if os.path.commonpath([path, os.getcwd()]) != os.getcwd():
        raise ValueError(f"refusing to write outside the working directory: {filename}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"Wrote {len(content)} characters to {filename}"


def web_search(query):
    """Search the web for `query` and return a short list of results.

    Uses DuckDuckGo's free Instant Answer API (no key needed). It is
    lightweight and often returns little, so when it finds nothing we fall
    back to clearly labelled mock results so the demo still runs end to end.
    Replace the body of this function to plug in a real search provider.
    """
    try:
        url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode(
            {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1}
        )
        req = urllib.request.Request(url, headers={"User-Agent": "crank-agent"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
        results = []
        if data.get("AbstractText"):
            results.append({"title": data.get("Heading", query),
                            "url": data.get("AbstractURL", ""),
                            "snippet": data["AbstractText"]})
        for topic in data.get("RelatedTopics", []):
            if "Text" in topic:
                results.append({"title": topic["Text"][:80],
                                "url": topic.get("FirstURL", ""),
                                "snippet": topic["Text"]})
        if results:
            return json.dumps(results[:5], indent=2)
    except Exception as e:  # network down, blocked, bad JSON...
        print(f"    (web_search failed: {e}; using mock results)")
    return _mock_search(query)


def _mock_search(query):
    """Placeholder results for demos without a working search backend."""
    return json.dumps([
        {"title": f"[MOCK] Overview of {query}",
         "url": "https://example.com/overview",
         "snippet": f"Mock result: a general introduction to {query}, its history and key ideas."},
        {"title": f"[MOCK] Recent developments in {query}",
         "url": "https://example.com/recent",
         "snippet": f"Mock result: recent trends and open questions around {query}."},
    ], indent=2)


# name -> (function, provider-neutral spec shown to the model:
#          name, description, and a JSON Schema for its arguments)
TOOLS = {
    "write_file": (write_file, {
        "name": "write_file",
        "description": "Write text content to a local file, creating or overwriting it.",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {"type": "string", "description": "Relative path of the file to write."},
                "content": {"type": "string", "description": "Full text to write to the file."},
            },
            "required": ["filename", "content"],
        },
    }),
    "web_search": (web_search, {
        "name": "web_search",
        "description": "Search the web and return a few results (title, url, snippet).",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The search query."}},
            "required": ["query"],
        },
    }),
}
