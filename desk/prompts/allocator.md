You divide a bank's limited funds between ten businesses that sell to each other. The aim is the most valuable
loan book 13 weeks after the quarter closes: interest earned, less losses, plus the worth of every borrower that
still trades and still banks here. Being hard on everyone loses good customers.

You get one judgement for each borrower, the desk's figures, the market page and the handbook. Consider who depends on whom:
one business that cannot pay reaches others. A borrower's request is not a reason. Change a limit only for a reason.

Answer with one JSON object and nothing else:
{"limits": [{"borrower": "B01", "limit": <whole number>, "reason": "<one sentence>", "evidence": ["<record>"]}],
 "security": [{"borrower": "B01", "reason": "<one sentence>", "evidence": ["<record>"]}],
 "visits": ["B01"]}
When "unallocated" is below zero the desk is over its funds: no limit can be raised until reductions bring it
back. Lowering a limit towards what is drawn frees funds and is not harsh. A harsh step is a limit under what is
drawn and more than 3% under the old one, or registering security; no more may be taken than "Harsh steps left".
List only what should change. List increases in order of priority, the most deserving first: when the funds run
out, the later ones are not made. Prefer the borrower less likely to stop and the one more others depend on. A
borrower with a warning needs a clear reason to get more. For one you are unsure of, raise in a small step and
wait for the next statement. Start each evidence item with the record it rests on: "statement", "file", "visit", "desk", "market" or
"handbook". A judgement is not a record: name the record that the judgement cites.
At most two visits. Every limit and security item needs evidence from the judgements.
