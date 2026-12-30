# Credit desk agent

Runs the Sim Hours business credit desk for one quarter. Agents judge; code reads, checks and writes
([DESIGN.md](DESIGN.md), [PLAN.md](PLAN.md)). Everything in the desk is fictional.

```
python3.11 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest        # no model calls, no network
```

## Credit

`desk/mcp.py`, `desk/llm.py` and the relay loop in `desk/door/` are adapted from our own Week 3 operator agent.
