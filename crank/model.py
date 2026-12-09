"""Model providers: the only place Crank talks to an AI model.

The runtime speaks a small provider-neutral format:
  - it sends either the opening user message (a string) or a list of tool
    results, and
  - gets back a Reply: the model's text plus any tool calls it wants made.

Each provider is a small "chat" class that keeps the conversation history in
its own API's format and translates to and from that neutral format.

Built-in providers:
  anthropic          Claude via the Anthropic API (the default)
  openai             OpenAI, or any OpenAI-compatible endpoint via `base_url`
  openai-compatible  alias for `openai`; reads better with Ollama, LM Studio,
                     OpenRouter, vLLM, llama.cpp server, ...

To add a provider, write a class with the same `send()` method and register
it in PROVIDERS at the bottom of this file.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

# Used when the agent YAML and the environment don't name a provider/model.
DEFAULT_PROVIDER = "anthropic"
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5"}  # other providers need an explicit model

# Claude models that accept server-side refusal fallbacks (see AnthropicChat).
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5",
                    "claude-opus-5", "claude-sonnet-5-5"}


class ModelError(Exception):
    """A provider failed (auth, network, bad request) — shown to the user as one line."""


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict | None  # None if the model sent arguments that aren't valid JSON


@dataclass
class Reply:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    status: str = "ok"  # "ok", "refused" (model declined), or "truncated" (hit output limit)


@dataclass
class ToolResult:
    call: ToolCall
    output: str
    is_error: bool = False


# ── Configuration ───────────────────────────────────────────────────────────

def resolve_config(yaml_model=None):
    """Work out which provider/model to use.

    Order: environment variables (CRANK_PROVIDER / CRANK_MODEL / CRANK_BASE_URL /
    CRANK_API_KEY_ENV) if CRANK_PROVIDER or CRANK_MODEL is set; otherwise the
    agent YAML's `model:` field; otherwise Claude.

    In the YAML, `model:` may be a plain string (a model name for the default
    provider) or a mapping with provider, name, base_url and api_key_env.
    """
    if os.environ.get("CRANK_PROVIDER") or os.environ.get("CRANK_MODEL"):
        cfg = {"provider": os.environ.get("CRANK_PROVIDER"),
               "name": os.environ.get("CRANK_MODEL"),
               "base_url": os.environ.get("CRANK_BASE_URL"),
               "api_key_env": os.environ.get("CRANK_API_KEY_ENV")}
    elif isinstance(yaml_model, dict):
        cfg = dict(yaml_model)
    elif isinstance(yaml_model, str):
        cfg = {"name": yaml_model}
    elif yaml_model is None:
        cfg = {}
    else:
        raise ValueError("`model:` must be a model name or a mapping with provider/name")

    if "api_key" in cfg:
        raise ValueError("don't put API keys in the YAML: store the key in an environment "
                         "variable and name it with `api_key_env`")
    unknown = set(cfg) - {"provider", "name", "base_url", "api_key_env"}
    if unknown:
        raise ValueError(f"unknown `model:` settings {sorted(unknown)}; "
                         "use provider, name, base_url, api_key_env")
    provider = (cfg.get("provider") or DEFAULT_PROVIDER).lower()
    if provider not in PROVIDERS:
        raise ValueError(f"unknown provider '{provider}'; available: {sorted(PROVIDERS)}")
    name = cfg.get("name") or DEFAULT_MODELS.get(provider)
    if not name:
        raise ValueError(f"provider '{provider}' needs a model name (`model: name:` or CRANK_MODEL)")
    return {"provider": provider, "name": name,
            "base_url": cfg.get("base_url"), "api_key_env": cfg.get("api_key_env")}


def create_chat(config, system_prompt, tools):
    """Start a conversation with the configured provider.

    `tools` are provider-neutral specs: {"name", "description", "parameters"}.
    """
    return PROVIDERS[config["provider"]](config, system_prompt, tools)


def _api_key(config, default_env):
    """Read the API key from the env var named in `api_key_env` (never from the YAML)."""
    env = config.get("api_key_env") or default_env
    return os.environ.get(env) if env else None


# ── Anthropic (Claude) ──────────────────────────────────────────────────────

class AnthropicChat:
    def __init__(self, config, system_prompt, tools):
        import anthropic
        self._anthropic = anthropic
        self.config = config
        # With no api_key_env, the SDK reads ANTHROPIC_API_KEY or an `ant auth login` profile.
        key = _api_key(config, None)
        self.client = anthropic.Anthropic(
            **({"api_key": key} if key else {}),
            **({"base_url": config["base_url"]} if config.get("base_url") else {}))
        self.system = system_prompt
        self.tools = [{"name": t["name"], "description": t["description"],
                       "input_schema": t["parameters"]} for t in tools]
        self.messages = []

    def send(self, message):
        if isinstance(message, str):
            self.messages.append({"role": "user", "content": message})
        else:  # all tool results go back in one user message
            self.messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": r.call.id,
                 "content": r.output, "is_error": r.is_error} for r in message]})

        kwargs = dict(model=self.config["name"], max_tokens=16000,
                      system=self.system, messages=self.messages)
        if self.tools:
            kwargs["tools"] = self.tools
        if self.config["name"] in _FALLBACK_MODELS:
            # If the model declines a request, the API retries it on a fallback model.
            kwargs.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        try:
            response = self.client.beta.messages.create(**kwargs)
        except self._anthropic.AuthenticationError:
            raise ModelError("not authenticated with Anthropic. "
                             "Run `ant auth login` or set ANTHROPIC_API_KEY.")
        except self._anthropic.APIError as e:
            raise ModelError(f"Anthropic API error: {e}")

        # Keep the full assistant turn (text, tool calls, any other blocks) in the history.
        self.messages.append({"role": "assistant", "content": response.content})
        return Reply(
            text="".join(b.text for b in response.content if b.type == "text").strip(),
            tool_calls=[ToolCall(b.id, b.name, b.input)
                        for b in response.content if b.type == "tool_use"],
            status={"refusal": "refused", "max_tokens": "truncated"}.get(response.stop_reason, "ok"),
        )


# ── OpenAI and OpenAI-compatible endpoints ──────────────────────────────────

class OpenAIChat:
    def __init__(self, config, system_prompt, tools):
        import openai
        self._openai = openai
        self.config = config
        base_url = config.get("base_url")
        key = _api_key(config, "OPENAI_API_KEY")
        if not key and not base_url:
            raise ModelError("no OpenAI API key: set OPENAI_API_KEY "
                             "(or name another variable with `api_key_env`)")
        # Local servers (Ollama, LM Studio, ...) usually ignore the key, but the SDK needs one.
        self.client = openai.OpenAI(api_key=key or "not-needed", base_url=base_url)
        self.tools = [{"type": "function", "function": t} for t in tools]
        self.messages = [{"role": "system", "content": system_prompt}]

    def send(self, message):
        if isinstance(message, str):
            self.messages.append({"role": "user", "content": message})
        else:  # this API takes one "tool" message per result
            self.messages += [{"role": "tool", "tool_call_id": r.call.id, "content": r.output}
                              for r in message]

        kwargs = dict(model=self.config["name"], messages=self.messages)
        if self.tools:
            kwargs["tools"] = self.tools
        where = self.config.get("base_url") or "OpenAI"
        try:
            completion = self.client.chat.completions.create(**kwargs)
        except self._openai.AuthenticationError:
            raise ModelError(f"authentication failed at {where}: check "
                             f"{self.config.get('api_key_env') or 'OPENAI_API_KEY'}")
        except self._openai.APIConnectionError:
            hint = "is the server running?" if self.config.get("base_url") else "check your network connection"
            raise ModelError(f"could not reach {where} — {hint}")
        except self._openai.APIError as e:
            raise ModelError(f"model API error from {where}: {e}")

        choice = completion.choices[0]
        msg = choice.message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            calls.append(ToolCall(tc.id, tc.function.name, args))

        # Record the assistant turn in plain dict form, which every compatible server accepts.
        turn = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            turn["tool_calls"] = [{"id": tc.id, "type": "function",
                                   "function": {"name": tc.function.name,
                                                "arguments": tc.function.arguments}}
                                  for tc in msg.tool_calls]
        self.messages.append(turn)

        status = "ok"
        if getattr(msg, "refusal", None) or choice.finish_reason == "content_filter":
            status = "refused"
        elif choice.finish_reason == "length":
            status = "truncated"
        return Reply(text=(msg.content or getattr(msg, "refusal", None) or "").strip(),
                     tool_calls=calls, status=status)


PROVIDERS = {
    "anthropic": AnthropicChat,
    "openai": OpenAIChat,
    "openai-compatible": OpenAIChat,
}
