# Crank

Simple open-source local AI agent runner. Define an agent in a YAML file and run it with one command: `crank run agent.yaml`. Runs the agent step by step on your machine using your tools and files. You own the process.

## Installation

Requires Python 3.9+.

```bash
git clone https://github.com/estimate706/Crank.git
cd Crank
pip install -e .
```

Crank works with any model that supports tool calling. By default it uses Claude: sign in with `ant auth login` (the Anthropic CLI), or set an API key:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

To use OpenAI, a local model (Ollama, LM Studio) or another provider instead, see [Choosing a model](#choosing-a-model).

## Run the example

```bash
crank run examples/research-agent.yaml
```

The agent searches the web, then writes a summary to `output/python-summary.md`. To run the same agent on a local model through Ollama: `crank run examples/research-agent-ollama.yaml`. You'll see a log like:

```
▶ Agent 'research-agent' (model: anthropic/claude-opus-5-5, max_steps: 10)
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
model:                              # optional: which model to use (default: Claude)
  provider: openai-compatible       #   anthropic | openai | openai-compatible
  name: llama3.1                    #   model name at that provider
  base_url: http://localhost:11434/v1   # optional: OpenAI-compatible endpoint
  api_key_env: MY_API_KEY           # optional: env var holding the API key
```

**How it runs:** Crank sends the goal to the model. If the model asks for a tool, Crank runs it and sends the result back. This repeats until the model replies without a tool call (goal complete) or `max_steps` is reached.

**Tools:**

- `write_file(filename, content)`: writes a file, relative to the directory you run Crank from (writes outside it are refused).
- `web_search(query)`: uses DuckDuckGo's free Instant Answer API. It often returns little; when it finds nothing, it returns results marked `[MOCK]` so the demo still runs. Replace `web_search` in `crank/tools.py` to use a real search provider.

## Choosing a model

Crank works with any model that supports tool calling. Set `model:` in the agent YAML. If you leave it out, Crank uses Claude (`claude-opus-5-5`).

| Provider | YAML | API key |
|---|---|---|
| Claude (default) | *(nothing)*, or `model: claude-sonnet-5-5` to pick another Claude model | `ant auth login` or `ANTHROPIC_API_KEY` |
| OpenAI | `provider: openai`<br>`name: <model>` | `OPENAI_API_KEY` |
| Ollama | `provider: openai-compatible`<br>`name: llama3.1`<br>`base_url: http://localhost:11434/v1` | none |
| LM Studio | `provider: openai-compatible`<br>`name: <loaded model>`<br>`base_url: http://localhost:1234/v1` | none |
| OpenRouter | `provider: openai-compatible`<br>`name: <provider/model>`<br>`base_url: https://openrouter.ai/api/v1`<br>`api_key_env: OPENROUTER_API_KEY` | `OPENROUTER_API_KEY` |

Any other server that speaks the OpenAI Chat Completions API (vLLM, llama.cpp server, Together, Groq, ...) works the same way: `provider: openai-compatible` plus its `base_url`. Put API keys in environment variables, never in the YAML; `api_key_env` names the variable to read.

For example, to run an agent on OpenAI:

```yaml
model:
  provider: openai
  name: your-openai-model
```

**Switching without editing the YAML:** set environment variables. If `CRANK_PROVIDER` or `CRANK_MODEL` is set, they replace the YAML's `model:` setting entirely:

```bash
CRANK_PROVIDER=openai-compatible CRANK_MODEL=llama3.1 \
CRANK_BASE_URL=http://localhost:11434/v1 \
  crank run examples/research-agent.yaml
```

The variables are `CRANK_PROVIDER`, `CRANK_MODEL`, `CRANK_BASE_URL` and `CRANK_API_KEY_ENV`.

**Adding a provider:** all model calls live in `crank/model.py`. Each provider is a small class that translates between its API and Crank's neutral format; add one to `PROVIDERS` to support another API.

## License

MIT. See [LICENSE](LICENSE).
