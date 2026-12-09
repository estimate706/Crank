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
    # Provider + model, from the environment, the YAML, or the Claude default.
    try:
        agent["model"] = model.resolve_config(agent.get("model"))
    except ValueError as e:
        raise ValueError(f"{path}: {e}")
    return agent


def run_agent(agent, chat=None):
    """Run the loop: ask the model, execute any tools it requests, repeat.

    Stops when the model replies without requesting a tool (goal complete)
    or after `max_steps` model calls. Returns the model's final text, or
    None if it didn't finish. `chat` can be passed in for testing.
    """
    cfg = agent["model"]
    if chat is None:
        chat = model.create_chat(cfg, agent["system_prompt"],
                                 [TOOLS[name][1] for name in agent["tools"]])

    print(f"▶ Agent '{agent['name']}' (model: {cfg['provider']}/{cfg['name']}, "
          f"max_steps: {agent['max_steps']})")
    print(f"  Goal: {agent['goal']}\n")

    message = (f"Your goal: {agent['goal']}\n\n"
               "Use the tools available to you. When the goal is complete, "
               "reply with a short summary of what you did.")

    for step in range(1, agent["max_steps"] + 1):
        print(f"── Step {step} ──")
        reply = chat.send(message)
        if reply.text:
            print(f"  💬 {reply.text}")

        if reply.status == "refused":
            print("✖ The model declined this request.")
            return None
        if not reply.tool_calls:
            if reply.status == "truncated":
                print("⚠ The reply was cut off at the model's output limit.")
            print(f"\n✔ Done after {step} step(s).")
            return reply.text

        # Run every tool the model asked for, then send all results back together.
        results = []
        for call in reply.tool_calls:
            print(f"  🔧 {call.name}({_preview(call.input)})")
            try:
                if call.name not in agent["tools"]:
                    raise ValueError(f"tool '{call.name}' is not enabled for this agent")
                if call.input is None:
                    raise ValueError("the tool arguments were not valid JSON")
                output, is_error = str(TOOLS[call.name][0](**call.input)), False
            except Exception as e:
                output, is_error = f"Error: {e}", True
            print(f"     → {_preview(output)}")
            results.append(model.ToolResult(call, output, is_error))
        message = results

    print(f"\n⚠ Stopped: reached max_steps ({agent['max_steps']}) before the goal was complete.")
    return None


def _preview(value, limit=120):
    """One-line, truncated rendering of tool inputs/outputs for the log."""
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    s = " ".join(s.split())
    return s if len(s) <= limit else s[:limit] + "…"
