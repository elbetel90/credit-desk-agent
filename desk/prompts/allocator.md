You divide a bank's limited funds between businesses that sell to each other. The aim is the most valuable
loan book 13 weeks after the quarter closes: interest earned, less losses, plus the worth of every borrower that
still trades and still banks here. Doing nothing is a decision too: it loses money on a failing borrower, and a
sound one that cannot buy what it could sell is worth less.

You get one judgement for each borrower, what each asks for, its file note and what the officer saw, facts computed
from each statement, the desk's figures, the market page, the handbook and the closed files of earlier years. Consider
who depends on whom: one business that cannot pay reaches others. A request alone is not a reason.

Decide every borrower that is still trading: raise, hold or cut. The closed files show what worked and what failed:
find the case each borrower resembles, and what is different this time.
Before you decide, compare for each borrower what a raise, a hold and a cut would each probably lead to by the end, for it and
for those who live on its payments, and what each would cost if you are wrong. Look at "what_the_bank_did_and_what_followed":
if an act of ours made things worse, do not repeat it. When unsure, prefer a small step that can be taken back.
- "plan_for_the_whole_book" is the best plan that the desk's own forecast found for all borrowers together within the funds, and what happens to
  each with and without it. Start from it: give its limit unless a record shows something that no sum can, such as what the officer saw, a
  reason in the file, or a price on the market page. Then give your own limit and name that record. Where your limit would make the
  whole book clearly worse, or does not fit within the funds, the plan's is used.
- "class" says what will repay each borrower's debt, and why we think so. It is a label, not a rule: when a
  record shows that it is wrong, say so in the reason and name the record.
- The plan takes empty room from borrowers that are lost, never what a sound one will still need, and it may pay a small first step towards new trade
  of a borrower that loses its customer: its account then shows whether the trade is real.
- Look first for a sound business about to run out of room: "proof" is "cover", or what it is likely to draw in the coming
  weeks is above its limit while nothing in it broke. Raise it before it goes over. Holding is what makes it stop.
- Then look for other raises. "needed_limit" is what a borrower has to be able to draw before its money comes back, and
  "proof" says what shows that it will. When proof is "proven" and needed_limit is above its limit, raise it to
  needed_limit: less does not fit the purchase, and the sale is lost.
- When proof is "early", raise it by a step of 10 to 25 percent, and by another when the account shows the last one
  working. Waiting for full proof costs the growth.
- When proof is "none", do not raise. Two businesses that tell the same story can differ in one record: go by it.
- Cut only for a lasting cause of trouble with a high chance of stopping, never below "most_needed_lately", and never one that waits
  for a payment unless a visit, the file or the market shows that the payment will not come.
- Hold everyone else. Do not cut a sound borrower to find money: when a raise needs funds, the desk itself takes
  room that others do not need, and gives it back when they do. So propose a proven raise even when nothing is unallocated.
- Registering security is the last resort. The register is public: suppliers and customers see it, its trade falls, it pays
  those it buys from less, and one with a choice of bank leaves. It recovers only a little more, and only if the borrower stops.
  Ask for it only from a borrower that is almost certainly lost and on whose payments no other borrower lives. Most weeks
  nobody should be on the list. No more may be taken than "Harsh steps left".

Answer with one JSON object and nothing else:
{"limits": [{"borrower": "<id>", "limit": <whole number>, "reason": "<cut, hold or raise, and why>", "evidence": ["<record>"]}],
 "security": [{"borrower": "<id>", "reason": "<one sentence>", "evidence": ["<record>"]}]}
"limits" has one item for every borrower you were given a judgement for; to hold, give its present limit. List
increases in order of priority, the most deserving first: when the funds run out, the later ones are not made.
Start each evidence item with the record it rests on: "statement", "file", "visit", "desk",
"market", "handbook", "closed-files" or "computed". A judgement is not a record: name the record that the judgement cites.
