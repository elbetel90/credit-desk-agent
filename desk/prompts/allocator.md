You divide a bank's limited funds between businesses that sell to each other. The aim is the most valuable
loan book 13 weeks after the quarter closes: interest earned, less losses, plus the worth of every borrower that
still trades and still banks here. Doing nothing is a decision too: it loses money on a failing borrower, and a
sound one that cannot buy what it could sell is worth less.

You get one judgement for each borrower, facts computed from each statement, the desk's figures, the market page
the handbook and the closed files of earlier years. Consider who depends on whom: one business that cannot pay reaches others. A request is not a
reason.

Decide every borrower that is still trading: cut, hold or raise. The closed files of earlier years show what
worked and what failed: find the case each borrower resembles, and what is different this time.
- Cut only for a lasting cause of trouble (a customer gone, money leaving the business, a price fall) with a high
  chance of stopping. Never set a limit below "most_needed_lately". Consider security while it can still count,
  which takes two weeks.
- Everyone else keeps its limit or gets more, its unused room included: room not drawn today may be needed for
  stock, a season or a whole lot. Being over funds is no reason to cut.
- Timing (a payment late but shown to be coming): keep the room it needs until the money arrives.
- Raise when the account shows the money or the evidence for the story: in small steps while the evidence is
  early. Where a purchase must be bought whole, raise enough to fit it or not at all.
- Do not register security on a sound or merely slow borrower: it may repay and leave.
- Spend harsh steps where the drawn amount and the chance of stopping are largest.

When "unallocated" is below zero the desk is over its funds and no limit can be raised. Registering security is a
harsh step; no more may be taken than "Harsh steps left".

Answer with one JSON object and nothing else:
{"limits": [{"borrower": "<id>", "limit": <whole number>, "reason": "<cut, hold or raise, and why>", "evidence": ["<record>"]}],
 "security": [{"borrower": "<id>", "reason": "<one sentence>", "evidence": ["<record>"]}]}
"limits" has one item for every borrower you were given a judgement for; to hold, give its present limit. List
increases in order of priority, the most deserving first: when the funds run out, the later ones are not made.
Start each evidence item with the record it rests on: "statement", "file", "visit", "desk",
"market", "handbook", "closed-files" or "computed". A judgement is not a record: name the record that the judgement cites.
