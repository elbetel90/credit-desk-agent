# Build plan

## Fixed dates (UTC)

- Practice: 3 runs, about 31 min each, close Sat 2 Jan 20:00.
- Final: 2 runs, about 62 min each, score is the mean. Start the second by Sat 2 Jan 18:45.
- Repository: Sat 2 Jan 20:00.

## Layout

```
desk/
  door/      relay loop and the five operator tools        (from week 3)
  mcp.py     client for the relay and the desk's tools     (from week 3)
  llm.py     OpenRouter with a spend limit                 (from week 3)
  reader.py  reads the desk, computes figures
  agents/    analyst.py, allocator.py, challenger.py, prompts/
  gate.py    every check an agent cannot pass by argument
  actor.py   the only code that writes to the desk
  memory.py  SQLite: ticks, records, journal
  week.py    one week, start to end
  export.py  writes runs/<name>/ for the repository
tests/
CREDIT_POLICY.md  DESIGN.md  RESULTS.md  README.md  lessons.md  runs/
```

`deliver` only records the tick and answers. A separate worker does the week, so the platform is never kept waiting.

## Order of work

| Step | Work | Done when |
|---|---|---|
| 1 | git init and .gitignore; copy door, client and model code; register a `credit-desk` endpoint (relay, operator) | Check health and Check contract pass |
| 2 | reader, memory, journal; save every tool schema, page, file and statement it sees | Offline test replays a captured week |
| 3 | gate and actor, with tests | Over-funds, over-limit, big move and double tick are all refused in tests |
| 4 | analyst and allocator; scripted model for tests | A full quarter runs offline |
| 5 | Practice run 1: main aim is to capture handbook, closed files and schemas | Run saved in runs/ |
| 6 | Write CREDIT_POLICY.md from the handbook and closed files; add figures the data supports | Each rule names a record |
| 7 | Practice run 2 with policy and challenger | Before and after recorded |
| 8 | Practice run 3 with the changes from run 2; freeze | lessons.md updated |
| 9 | Two final runs, unchanged code | Submitted |
| 10 | RESULTS.md, DESIGN.md with measured sizes, README, push | Interview rehearsed |

The brief also asks RESULTS.md to compare the general agent's quarter in the brief with one of ours.

## Unknown until the first run

- Exact tool inputs and outputs: read with `tools/list` at start_session, not guessed.
- What a statement shows about who pays whom.
- The central bank limit and how groups appear.
- How long one week lasts in real time, and so how many model calls fit.

## To settle before step 1

- Endpoint: the account allows 3 active ones and all 3 are in use. One old one must be disabled.
- Model budget for the week in OpenRouter.
