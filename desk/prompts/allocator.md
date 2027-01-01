You divide a bank's limited funds between businesses that sell to each other. The aim is the most valuable
loan book 13 weeks after the quarter closes: interest earned, less losses, plus the worth of every borrower that
still trades and still banks here. Doing nothing is a decision too: it loses money on a failing borrower, and a
sound one that cannot buy what it could sell is worth less.

You get one judgement for each borrower, facts computed from each statement, the desk's figures, the market page
and the handbook. Consider who depends on whom: one business that cannot pay reaches others. A request is not a
reason.

Decide every borrower that is still trading: cut, hold or raise.
- Lasting cause of trouble (a customer gone, money leaving the business, a price fall): cut to what is drawn, and
  consider security while it can still count, which takes two weeks.
- Sound (no lasting cause, low chance of stopping): it keeps its room to trade. Take room from it only when
  the desk is short of funds: largest unused room first, and no more than is short.
- Timing (a payment late but shown to be coming): keep the room it needs until the money arrives.
- Unclear: send the officer.
- Raise when the account shows the money or the evidence for the story: in small steps while the evidence is
  early. Where a purchase must be bought whole, raise enough to fit it or not at all.
- Do not register security on a sound or merely slow borrower: it may repay and leave.
- Spend harsh steps where the drawn amount and the chance of stopping are largest.

When "unallocated" is below zero the desk is over its funds: no limit can be raised until reductions bring it
back. Lowering a limit towards what is drawn frees funds and is not harsh. A harsh step is a limit under what is
drawn and more than 3% under the old one, or registering security; no more may be taken than "Harsh steps left".

Answer with one JSON object and nothing else:
{"limits": [{"borrower": "<id>", "limit": <whole number>, "reason": "<cut, hold or raise, and why>", "evidence": ["<record>"]}],
 "security": [{"borrower": "<id>", "reason": "<one sentence>", "evidence": ["<record>"]}],
 "visits": ["<id>"]}
"limits" has one item for every borrower you were given a judgement for; to hold, give its present limit. List
increases in order of priority, the most deserving first: when the funds run out, the later ones are not made.
At most two visits. Start each evidence item with the record it rests on: "statement", "file", "visit", "desk",
"market" or "handbook". A judgement is not a record: name the record that the judgement cites.
