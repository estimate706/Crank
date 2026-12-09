"""The model backend: the one place Relay talks to an AI model.

To swap models, change DEFAULT_MODEL (or set `model:` in the agent YAML),
or replace `call_model` with a function that takes the same arguments and
returns an object with `.content` (list of text / tool_use blocks) and
`.stop_reason` ("end_turn", "tool_use", ...), shaped like an Anthropic
Messages API response.
"""

import anthropic

DEFAULT_MODEL = "claude-opus-5-5"

_client = None


def call_model(model, system_prompt, messages, tools):
    """Send the conversation so far to Claude and return its response."""
    global _client
    if _client is None:
        # Reads credentials from ANTHROPIC_API_KEY (or an `ant auth login` profile).
        _client = anthropic.Anthropic()
    return _client.beta.messages.create(
        model=model,
        max_tokens=16000,
        system=system_prompt,
        tools=tools,
        messages=messages,
        # If the model declines a request, the API retries it on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
