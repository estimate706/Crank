"""Load an agent YAML file and run the tool-calling loop."""

import json

import yaml

from . import model
from .tools import TOOLS


def load_agent(path):
    """Read and validate an agent definition."""
    with open(path, encoding="utf-8") as f:
        agent = yaml.safe_load(f) or {}
    for key in ("name", "goal"):
        if not agent.get(key):
            raise ValueError(f"{path}: missing required field '{key}'")
    unknown = [t for t in agent.get("tools", []) if t not in TOOLS]
    if unknown:
        raise ValueError(f"{path}: unknown tools {unknown}; available: {list(TOOLS)}")
    agent.setdefault("system_prompt", "You are a helpful assistant. Complete the goal step by step.")
    agent.setdefault("tools", [])
    agent.setdefault("max_steps", 10)
    agent.setdefault("model", model.DEFAULT_MODEL)
    return agent


def run_agent(agent, call_model=model.call_model):
    """Run the loop: ask the model, execute any tools it requests, repeat.

    Stops when the model replies without requesting a tool (goal complete)
    or after `max_steps` model calls. Returns the model's final text.
    """
    tools = [TOOLS[name][1] for name in agent["tools"]]
    messages = [{"role": "user", "content": f"Your goal: {agent['goal']}\n\n"
                 "Use the tools available to you. When the goal is complete, "
                 "reply with a short summary of what you did."}]

    print(f"▶ Agent '{agent['name']}' (model: {agent['model']}, max_steps: {agent['max_steps']})")
    print(f"  Goal: {agent['goal']}\n")

    for step in range(1, agent["max_steps"] + 1):
        print(f"── Step {step} ──")
        response = call_model(agent["model"], agent["system_prompt"], messages, tools)
        # Keep the full assistant turn (text + tool calls) in the history.
        messages.append({"role": "assistant", "content": response.content})

        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if text:
            print(f"  💬 {text}")

        if response.stop_reason == "refusal":
            print("✖ The model declined this request.")
            return text
        if response.stop_reason != "tool_use":
            print(f"\n✔ Done after {step} step(s).")
            return text

        # Run every tool the model asked for, then send all results back in one message.
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            print(f"  🔧 {block.name}({_preview(block.input)})")
            func = TOOLS[block.name][0] if block.name in agent["tools"] else None
            try:
                if func is None:
                    raise ValueError(f"tool '{block.name}' is not enabled for this agent")
                output, is_error = str(func(**block.input)), False
            except Exception as e:
                output, is_error = f"Error: {e}", True
            print(f"     → {_preview(output)}")
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": is_error})
        messages.append({"role": "user", "content": results})

    print(f"\n⚠ Stopped: reached max_steps ({agent['max_steps']}) before the goal was complete.")
    return None


def _preview(value, limit=120):
    """One-line, truncated rendering of tool inputs/outputs for the log."""
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    s = " ".join(s.split())
    return s if len(s) <= limit else s[:limit] + "…"
