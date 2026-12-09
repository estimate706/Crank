"""Command line entry point: `relay run agent.yaml`."""

import argparse
import sys

import anthropic

from .runtime import load_agent, run_agent


def main(argv=None):
    parser = argparse.ArgumentParser(prog="relay", description="Run a local AI agent from a YAML file.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run an agent")
    run.add_argument("agent_file", help="path to the agent YAML file")
    args = parser.parse_args(argv)

    try:
        agent = load_agent(args.agent_file)
    except (OSError, ValueError) as e:
        sys.exit(f"relay: {e}")
    try:
        result = run_agent(agent)
    except anthropic.AuthenticationError:
        sys.exit("relay: not authenticated. Run `ant auth login` or set ANTHROPIC_API_KEY.")
    except anthropic.APIError as e:
        sys.exit(f"relay: model API error: {e}")
    sys.exit(0 if result is not None else 1)


if __name__ == "__main__":
    main()
