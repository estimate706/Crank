# Crank

Simple open-source local AI agent runner. Define an agent in a YAML file and run it with one command: `crank run agent.yaml`. Runs the agent step by step on your machine using your tools and files. You own the process.

## Installation

Requires Python 3.9+.

```bash
git clone https://github.com/estimate706/Crank.git
cd Crank
pip install -e .
```

Crank uses Claude via the Anthropic API. Sign in with `ant auth login` (the Anthropic CLI), or set an API key:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

## Run the example

```bash
crank run examples/research-agent.yaml
```

The agent searches the web, then writes a summary to `output/python-summary.md`. You'll see a log like:

```
▶ Agent 'research-agent' (model: claude-opus-5-5, max_steps: 10)
  Goal: Research the history of the Python programming language ...

── Step 1 ──
  🔧 web_search({"query": "history of Python programming language"})
     → [ { "title": "Python (programming language)", ...
── Step 2 ──
  🔧 write_file({"filename": "output/python-summary.md", "content": "# Python ..."})
     → Wrote 1432 characters to output/python-summary.md
── Step 3 ──
  💬 I researched Python's history and wrote a summary to output/python-summary.md.

✔ Done after 3 step(s).
```

## Agent YAML format

```yaml
name: example-agent                 # required: a label for logs
goal: "Research a topic and write a short summary to a file"   # required: what the agent should achieve
system_prompt: "You are a helpful research assistant. Complete the goal step by step."  # optional
tools:                              # optional: which built-in tools the agent may use
  - web_search
  - write_file
max_steps: 10                       # optional (default 10): max model calls before stopping
model: claude-opus-5-5              # optional: override the default model
```

**How it runs:** Crank sends the goal to the model. If the model asks for a tool, Crank runs it and sends the result back. This repeats until the model replies without a tool call (goal complete) or `max_steps` is reached.

**Tools:**

- `write_file(filename, content)`: writes a file, relative to the directory you run Crank from (writes outside it are refused).
- `web_search(query)`: uses DuckDuckGo's free Instant Answer API. It often returns little; when it finds nothing, it returns results marked `[MOCK]` so the demo still runs. Replace `web_search` in `crank/tools.py` to use a real search provider.

**Swapping models:** all model calls go through `call_model` in `crank/model.py`. Change `DEFAULT_MODEL`, set `model:` in the YAML, or replace that function to use another provider.

## License

MIT. See [LICENSE](LICENSE).
