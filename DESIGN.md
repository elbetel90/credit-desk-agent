# Credit desk: design

Status: fifteen practice runs. Fourteen scored 0, the last one 14: both suppliers with signed papers were carried until they were paid, and a false story of new trade cost one small step. Changed since, not yet in a run: answers are given the real length of the week, and Opus 5.6 is used where there is time.

## Rule of the design

Agents judge. Code reads, checks and acts. No model holds a tool that changes the desk.

## Flow of one week

```
tick -> controller: store it, skip if already worked
     -> reader (code): desk, files, statements, pages -> figures per borrower
     -> analysts (10, in parallel): one judgement per borrower
     -> officer visits (code picks: unseen first; whose payer broke off, requests a visit can decide, then the riskiest) -> analyst again for visited borrowers
     -> code: what each needs (drawn, waiting suppliers, purchases to come) and whether its proof names a record
     -> code: the year before, who pays whom among the borrowers, likely drawn in 4 weeks, and what our own acts led to
     -> diagnosis (code): what kind of trouble each account shows
     -> plan (code): one plan for the whole book within the funds, compared with doing nothing
     -> allocator: follows the plan, or names the record that speaks for another limit; security
     -> code: the allocator's limit is taken where it fits, the forecast cannot tell the two apart, and it cuts no deeper than the plan
     -> challenger: harsh steps, and risky increases that the forecast does not carry to the valuation (not a first small step of new trade)
     -> gate (code): funds, single-borrower/group limit, move size
     -> actor (code): a limit for every borrower (held if nothing passed), security, the outlook when due
     -> memory: what was read, judged, decided, filed
```

## Agents

| Agent | Job | Tools | Model |
|---|---|---|---|
| Analyst, one call per borrower | Is the money moving? Can it repay? Chance it stops trading; what it has to draw, and what proves that comes back | none | Haiku 5.5 |
| Allocator, one call | Check the plan for the whole book against what no sum shows, and change it with a reason; security; sees requests, file notes and visits | none | Opus 5.6 with 75 seconds or more left, else GLM 5.4 |
| Challenger, only when triggered | Find evidence against a move; spot lending that only keeps a failing business alive | none | Opus 5.6, else GLM 5.4 |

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

## Diagnosis

`desk/diagnosis.py` tells apart troubles that look alike in one week, by how the money moves:

| Trouble | Mark on the account | What it means for lending |
|---|---|---|
| Payer late | broke off at once, still pays our other borrowers | room until it pays is likely to come back |
| Payer weak or gone | broke off at once, pays the others less too, or nothing | new money seldom comes back |
| Customer leaving | fades over many months | never catches up; only new trade helps |
| Trade shrinking | counter sales fall a little every month | the same |
| Sums going round | in and out with one party match | no trade behind it; it cannot repay |
| Season, whole lots | the same weeks a year ago | its room is kept for it; part of a lot buys nothing |

Nothing depends on a name, a line of business or an amount. The analyst's reading moves the chance that a payer returns, and a record from
outside the account (visit, file, market) can nearly rule it out.

## The plan

`desk/forecast.py` plays the book on to the valuation under the handbook's rules, over 40 outcomes of which payers return and when.
`desk/plan.py` looks for the limits that leave the whole book best off within the funds:

- a loss is charged also to those who live on the borrower's payments, and one that cannot repay at the end counts as lost
- papers the officer saw decide about a late payer: approved by the payer, it paid in all seven saved accounts carried to that week, 11 weeks after it broke off; not signed, it never paid (four accounts, closed file 9). One that pays others less too pays only about 30% of what it owes (two accounts)
- what was spent on new trade brings back half of it a week from the third week on (closed file 2). With that the forecast also gives back the weekly limits of the building supplier in the brief's quarter, which lived on about 70% of its request
- each agent has to answer in time (55%, 85% and 95% of the week, whose length is measured from the run's own clock up to midnight); without the allocator the plan is carried out as it is
- a raise that is more than the desk says is free is made smaller, not lost
- only a need with a date, a season, keeps its room empty. Room kept for one is room another cannot draw, and a desk over its funds can raise nobody
- a supplier whose customer stopped gets nothing from that trade for three weeks, then sells 70% of it to others, and nearly all after two months (two saved accounts, closed file 4): it is carried over the gap
- a sound borrower kept over its limit in its season repays and goes to another bank: its worth is lost, not its debt (two of three in the saved runs)
- the question for each borrower is what it has to buy next, when that comes back, and what happens if it cannot: the lots of a season are
  funded in their weeks when the buyer's advance is in the account, and no longer after the last one; one that buys in whole lots every week keeps room for the next
- nobody is offered more than it asked for, or than 1.6 times its opening limit when it asked for nothing (provisional)
- funds that lie idle may pay for such lots also when the gain is small, if no outcome is the worse for it
- the funds of a raise that the challenger turns down go to the next best use in the same week
- a payer that came back counts at its usual sum; one that sends nothing at all is gone (0 of 4 in our runs returned, against 6 of 16 that still sent a little)
- a borrower that loses its customer may get a small first step (`trial`, 5% of what it asks) towards new trade. The account decides the next: money spent on something new opens it, cash drawn ends it, and the forecast counts on that
- if no plan is clearly better than doing nothing (2% of what is drawn), every limit stays

What it is worth. `python -m evals.quarter` plays whole quarters on an invented desk. On 16 new books with fair judgement this version leaves about 4,700 a book,
the version before it 2,300 (+2,400, give or take 1,700: likely better, not proven). That desk first let new trade bring back 20 to 40%; there this version did no better than the one before
(-300, give or take 3,400). We set it to the half that closed file 2 and the brief both show.
On the same 16 books doing nothing leaves -2,000. The gain comes from the books where the new trade is real (+14,300 a book over doing nothing, against +800 where it is false). Where the analyst calls every short borrower lost, the desk is no better than doing nothing (8 books): a known weakness.
One book moves by up to 15,000 on whether a story of new trade is true. Tried and dropped: limits set by a borrower's class (`desk/classes.py` is now only a label),
a reserve of funds, and lending out the room of a season. That desk was written by us from the same runs: this is no proof of a score.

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
- a raise larger than its proof supports: 10% without proof, 25% on first signs, to cover a sound business that is short for a time, or for a first step of new trade, and with proof what is needed, at most double in a week (provisional). It is corrected to that size; a harsh step (below drawn and more than 3% under the old limit)
  needs the challenger to agree
- more than two visits in a week
- a borrower or group using more than the central bank's limit: unused room is taken back
- proof that rests only on what a borrower says: it must come from the account or the officer
- a veto by the challenger on room that the forecast shows will carry a sound borrower to the valuation: in the eleventh run it refused four such raises, and the borrower stopped
- a cut that the plan does not make, whoever asks for it; the plan takes unused room only, never below what is drawn
- a raise that the plan shows to be clearly worse for the book. Room that was taken may be given back up to the opening limit
- security that does not leave the whole book clearly better off (by 10% of what the borrower draws, provisional)
- more than two harsh steps in four weeks, counting security (provisional; more would cut the desk's funds)
- a move on a borrower that stopped trading; security that is already registered
- security unless a borrower is judged lost (80% or more, lasting cause) two weeks running and no other borrower lives on its payments (provisional)
- a cut for a borrower judged failing once only, before an officer has gone there
- treating a borrower as failing because of a payer that still pays others, unless a visit, the file or the market shows that something broke
- covering a borrower only because its payer still pays a little, when that payer pays our other borrowers less too and never recovered before
- a limit with no reason, or a reason that cites no record
- any write not listed: `credit_set_limit`, `credit_ask_security`, `credit_send_officer`, `credit_file_outlook`

When funds run short, increases are made in the plan's order. A warning is raised when a chance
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
