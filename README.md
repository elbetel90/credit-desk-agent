# Credit desk agent

Runs the Sim Hours business credit desk for one quarter. Agents judge; code reads, checks and writes
([DESIGN.md](DESIGN.md), [PLAN.md](PLAN.md)). Everything in the desk is fictional.

```
python3.11 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest        # no model calls, no network
```

## Run in Sim Hours

Register an endpoint on the operator contract with the relay transport. Save its key in
`~/.config/simhours/credit-desk-relay.key` (mode 600), then run both:

```
.venv/bin/python -m desk.door     # answers Sim Hours
.venv/bin/python -m desk.worker   # works the ticks
```

Without a model the worker sets every limit again as it stands. The worker calls a model only with `OPENROUTER_API_KEY` set and `live_limit_usd` in `models.yaml` above 0.
`models.yaml` names the models: Claude Haiku 5.5 for the analysts, Claude Opus 5.6 for the allocator and challenger when the week leaves enough time, and GLM 5.4 when it does not.
`python -m evals.run 1 2` plays one week of the real agents on invented books (the numbers are seeds), inside `eval_limit_usd`.
`python -m evals.quarter` plays whole quarters beside the same quarters left alone. It is free: a stand-in answers for the agents.
Each book has five pairs of businesses that differ in one record; a pair passes only when both sides are right.

`.local/events.jsonl` holds every message from and to Sim Hours and every model call, with times; tokens and keys are blanked.
What a run saves stays in `.local/`, which is not committed.

## Credit

`desk/mcp.py`, `desk/llm.py` and the relay loop in `desk/door/` are adapted from our own Week 3 operator agent.
