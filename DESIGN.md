# Credit desk: design

Status: tested against an invented desk and one practice run with no model; the agents have not yet run on a real model. Sizes are budgets, to be replaced with measured figures from runs.

## Rule of the design

Agents judge. Code reads, checks and acts. No model holds a tool that changes the desk.

## Flow of one week

```
tick -> controller: store it, skip if already worked
     -> reader (code): desk, files, statements, pages -> figures per borrower
     -> analysts (10, in parallel): one judgement per borrower
     -> officer visits (code picks: unseen first, requests a visit can decide, then the riskiest) -> analyst again for visited borrowers
     -> code: what each needs (drawn, waiting suppliers, purchases to come) and whether its proof names a record
     -> code: the year before, who pays whom among the borrowers, likely drawn in 4 weeks, and what our own acts led to
     -> allocator: proposed limits and security; code adds proven raises, and cover for sound borrowers, that it left out
     -> challenger: harsh steps, increases over 10%, any increase at a 30% or higher chance of stopping
     -> code: who gets scarce funds first: a sound business about to run out, then a proven purchase, then the rest
     -> code: idle room pays for raises, the idlest first, no more than is short; while the desk is over its funds it is freed without a raise too
     -> gate (code): funds, single-borrower/group limit, move size
     -> actor (code): a limit for every borrower (held if nothing passed), security, the outlook when due
     -> memory: what was read, judged, decided, filed
```

## Agents

| Agent | Job | Tools | Model |
|---|---|---|---|
| Analyst, one call per borrower | Is the money moving? Can it repay? Chance it stops trading; what it has to draw, and what proves that comes back | none | Haiku 5.5 |
| Allocator, one call | Decide who is raised and in what order, and security; sees requests, file notes and visits | none | GLM 5.4 |
| Challenger, only when triggered | Find evidence against a move; spot lending that only keeps a failing business alive | none | GLM 5.4 |

## Context

| Agent | Enters | Source | Budget (tokens) | Kept out |
|---|---|---|---|---|
| Analyst | Borrower file; figures computed from its statement; raw last 6 weeks; its visit notes; its memory record; handbook rules that apply; lessons | file, statement, officer, memory, closed files, market | 6,000 | Other borrowers, funds, its requested amount where possible |
| Allocator | Ten judgements; trade and group links; funds, limits, drawn; market summary; last week's decisions; requests; closed files | analysts, desk, market and closed-files pages | 7,000 | Raw statements and files |
| Challenger | The proposed move, its judgement, that borrower's figures, matching closed cases | allocator, statement, closed files | 4,000 | The allocator's reasoning, so it judges afresh |

Each analyst returns a fixed shape: `verdict, chance_of_stopping, evidence[] (record and week), contradictions[],
would_change_if, confidence`. A claim with no record behind it is rejected by code.

## What code computes

Weekly inflows and their trend, outflows, use of the limit, missed or late payments, payers and how much depends on each,
money that goes round between borrowers, and new borrowing used to repay old. Models receive figures, not sums to do.

## Compared with doing nothing

Spotting trouble and helping are two questions. The analyst answers the first. `desk/forecast.py` answers the second with arithmetic: it
plays the whole book on to the valuation under the handbook's rules, once as it stands and once with the move, over the same 60
outcomes of whether and when slow payers pay again. A move is charged with what it does to those who live on the borrower's payments.
Each gain is kept in the journal as `forecast`. It is a veto and proposes nothing.

What it is worth: on eight saved runs its error (Brier) for who stops in the quarter was 0.21 in week 2 and 0.10 in week 4, worse than the analyst's 0.12 and
0.08, and 0.02 in week 6 and 0.08 in week 8, better than 0.11 and 0.19. So early in a quarter it may not overrule the analyst alone. Its chances that a payer returns
are provisional.

`python -m evals.quarter` plays whole quarters on an invented desk that answers to our limits, each beside the same quarter left alone.
Judgements come from a stand-in, so it is free, and it tests the code's decisions and not the agents' reading.

Two things it showed. Freeing idle room without a raise to pay for changed no result on 34 books. And a rule that gave
sound borrowers more room from week 10 to last until the valuation never acted: failed loans had used the funds by then. What carries them past
week 13 is the raise made in the first weeks, so there is no separate rule for the end.

## Memory

| Kept | Scope | Holds |
|---|---|---|
| Borrower record | one quarter | judgement, evidence, outlook, visits, what would reverse it |
| Desk journal | one quarter | every read, decision, reason and write, with the week |
| Lessons | across quarters | rules that held on more than one quarter; added by a person after reading a result |

A week's context carries the borrower record, never the journal.

## What an agent may not do

Code refuses, and records the refusal:

- a total of `max(limit, drawn)` above the desk's funds
- a borrower or group above the central bank's limit (value taken from the handbook and NBE SBB/87)
- an increase of more than 10% for a borrower whose chance of stopping is 20% or more, or unknown (provisional)
- evidence that names no record, or one that was not read (this does not prove the record says it)
- a raise larger than its proof supports: 10% without proof, 25% on first signs or to cover a sound business that is short for a time, and with proof what is needed, at most double in a week (provisional). It is corrected to that size; a harsh step (below drawn and more than 3% under the old limit)
  needs the challenger to agree
- more than two visits in a week
- a borrower or group using more than the central bank's limit: unused room is taken back
- unused room for a borrower likely to stop for a lasting cause (60% or more, provisional), beyond what it has needed lately
- any cut for a borrower without that cause and chance, except room it does not need, taken to pay for a raise and given back up to its opening limit
- proof that rests only on what a borrower says: it must come from the account or the officer
- a cut below the most a borrower has needed in the last eight weeks, worked back from its statement. Idle room of one that has paid back may go lower: it keeps what the forecast needs and at least half its opening limit (provisional)
- more than two harsh steps in four weeks, counting security (provisional; more would cut the desk's funds)
- a move on a borrower that stopped trading; security that is already registered
- security unless a borrower is judged lost (80% or more, lasting cause) two weeks running and no other borrower lives on its payments (provisional)
- a cut for a borrower judged failing once only, before an officer has gone there
- treating a borrower as failing because of a payer that still pays others, unless a visit, the file or the market shows that something broke
- covering a borrower only because its payer still pays a little, when that payer pays our other borrowers less too and never recovered before
- taking idle room where no year of the account shows that nothing is coming, or where any outcome of the forecast uses it. Room for a purchase that does not fit under the limit is idle
- a cut or security that does not leave the whole book clearly better off than doing nothing (by 10% of what the borrower draws, provisional)
- a cut for a borrower that waits for a payer, unless a visit, the file or the market shows that the payer is gone
- a raise that the forecast shows to be clearly worse than doing nothing, when the analyst does not see a matter of timing either
- a cover too small for what the borrower has to buy, when its everyday trade is not short
- a limit with no reason, or a reason that cites no record
- any write not listed: `credit_set_limit`, `credit_ask_security`, `credit_send_officer`, `credit_file_outlook`

When funds run short, increases are made in the allocator's order of priority. A warning is raised when a chance
of stopping rises 15 points in a week, or what would have reversed the last view has happened. A warned borrower
gets no increase without the challenger.

## When things fail

| Fault | Response |
|---|---|
| Tick arrives twice | Keyed by run and event id; worked once |
| Tick after week 13 | The desk is read and saved; no agent runs and nothing is written (week counted from ticks, to be confirmed) |
| Restart mid-week | Each write has a key (run, week, tool, borrower); the desk is read before it is sent again |
| Model fails or answers badly | One retry, then that limit is left unchanged; an outlook is still filed from the last judgement |
| `stop` | No further calls or writes |
| A tick's reply | Sent at once; the work follows. Ticks come every 120 seconds whenever we reply, so a week has to be worked in that time |
| Tick before `start_session` | Kept, and worked when the run opens |

## Why more than one agent

| Part | Reason | Proof required in runs/ |
|---|---|---|
| Analyst per borrower | One borrower's story cannot colour another's; contexts stay small | A decision that follows from a statement figure |
| Allocator | Only place that sees scarce funds and links between borrowers | A limit cut to fund another, or because of a chain |
| Challenger | The allocator is not checked by the one who proposed | A move it changed. If none after two runs, remove it |
