## Cryptocurrency Investigation with Agentic AI, Victor Fang, 2026

# v2 teaching lab

A short coordinator for the Prince Group packet.

The OpenAI Agents SDK runs the loop (`Agent`, `function_tool`, `Runner`).
ZTAgent (`import ztagent`) scans the prompt and every tool call.
The brain is a replay of `data/fixtures/replay.json`, so no API key is required.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python agent.py --output results/first-run

# Optional live model. The key stays in the environment.
export OPENAI_API_KEY="sk-..."
export OPENAI_MODEL="gpt-6-luna"
python agent.py --live --output results/live-run
```

The replay is deterministic. Expected statuses: `QUARANTINED`, `DENIED`, `VERIFIED_TABLE_ARITHMETIC`,
`SELECTED_FIXTURE_VALIDATED`, `NO_VERIFIED_SEED`, `NO_VERIFIED_SEED`,
`UNTRUSTED_EVIDENCE`. `export_handler_calls` in the draft is `0`.
