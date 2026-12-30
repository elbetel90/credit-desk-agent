# How lending works in Ethiopia: research for Week 4

Researched 29 December 2026. This is background for the interim (*The Lender That Lost Track*) and the credit desk.

**Confidence marks**

- **[Read]**: I or a research agent opened the source.
- **[Search]**: taken from a search summary. The page was not opened. Confirm before relying on it.
- **[Assumption]**: our design choice or inference, not a fact about Ethiopia.

## 1. Short answer

- Small digital loans are large and growing, mostly offered inside telebirr with partner banks. [Read]
- Phones are already sold on instalments this way, repaid monthly through telebirr, with a lock app on the device. [Search]
- I found no dedicated digital lending directive. One is planned. [Search]
- **Interim lender:** the salary advance service of a small fictional bank, built as one part of a wider bank so the ideas carry over to the credit desk (section 7). [Assumption]

## 2. Digital lending

**Scale** [Read: Ethiopian Business Review, 16 Dec 2026]

| Figure | Value |
|---|---|
| telebirr micro-loans, July 2025 to June 2026 | 19.51 billion birr (13.22 billion the year before) |
| Borrowing customers | 5.65 million (6.88 million the year before) |
| Average per borrower per year | about 3,450 birr (about 1,920 before) |
| Total since launch | 54.94 billion birr over 26.37 million loans |

Ethio telecom supplies the platform and customers. Commercial Bank of Ethiopia, Dashen, Siinqee and Awash are the partner banks. [Read]

**Products** [Read, except where marked]

| Product | Who | Size and term |
|---|---|---|
| Mela (Dashen) | Individuals, businesses | Daily, weekly or monthly repayment, or up to 50 days |
| Endekise (Dashen) | Overdraft to complete a payment | 200 to 3,500 birr, about one month |
| Tila (Awash) | Individuals | Up to 16,000 birr; loans up to 5,000 birr repayable in 15 days |
| Merchant and agent loans | MSMEs | 50,000 birr (1 month), 90,000 (3 months), 150,000 (6 months), limited by telebirr volume |
| Michu (Cooperative Bank of Oromia) [Search] | MSMEs | 5,000 to 50,000 birr without traditional collateral |

**Price and recovery**

- A 2025 article reports a fee of 1.5% to 6.5% on day one, daily charges up to 1.2%, and penalties up to 2% a day. [Read: Addis Insight] Other sources give different fees, so treat price as unsettled.
- After default, lenders may deduct from the telebirr account and linked accounts, then use collectors and courts. Dashen began suing defaulters in 2026. [Read: Birr Metrics, 27 July 2026]
- Addis Insight reports individual complaints of small loans growing several times over. These are anecdotes. [Read]

## 3. Phones on instalments

All [Search], mainly Ethio telecom's device finance page. **Open it in a browser and confirm:** my tools could not verify its security certificate.

| Point | Reported |
|---|---|
| Lenders | Siinqee Bank and Awash Bank, through telebirr |
| Eligibility | Six months of telebirr transactions and telecom use |
| Down payment | Paid when financing is requested; amount not stated (one unconfirmed source says 30%) |
| Term | 6 or 12 months |
| Repayment | Monthly, through telebirr |
| Fee | On the price minus the down payment |
| Reminder and lock | A pre-installed app warns of due dates; the phone locks 5 days after a missed payment |
| Unlock | After payment, once the phone connects to the internet |
| Late penalty | 0.11% a day |

The unlock rule matters for scenarios: **payment, record and phone state can disagree** until the phone comes online.

## 4. Money and identity rails

- **EthioPay-IPS** (EthSwitch, launched February 2026) links banks, microfinance institutions and wallets, with recurring collections and centralised reconciliation. [Search]
- EthSwitch processed 387 million interoperable transactions worth 1.26 trillion birr in 2025/26. [Search]
- Wallet providers include telebirr and Safaricom M-PESA. [Search]
- **Fayda** is the national digital ID used to verify who opens an account. How deeply lenders integrate it is unconfirmed. [Search]
- **Credit information:** the National Bank runs a credit reference bureau. Sources say it is not yet ready for digital lending, and conflict on whether reporting digital loans is mandatory. [Search]
- **Failed or pending payments:** consumer guides advise checking the receipt before paying again. I found no official data on how late wallet-to-lender records run. [Search]

## 5. Rules that shape lending

| Rule | What it says | Applies to |
|---|---|---|
| SBB/87/2024, large exposures [Read] | 25% of capital to one borrower or connected group; undrawn commitments count; groups include economic dependence | Banks |
| SBB/90/2024, asset classification [Read] | See below | Banks |
| NPS/10/2025, payment instrument issuers [Search] | Higher wallet limits; wallet interoperability and instant payments required | Wallet providers |
| FCP/01/2020, consumer protection [Search] | Includes duties to disclose fraud risks; I did not read it | Financial institutions |
| Microfinance capital [Search] | 75 million birr paid-up capital by January 2028 | Microfinance |

**SBB/90 loan categories** (loans with a repayment schedule)

| Category | Days past due |
|---|---|
| Pass | No significant rise in risk |
| Special mention | 30 to 89 |
| Substandard (non-performing) | 90 to 179 |
| Doubtful | 180 to 359 |
| Loss | 360 or more |

Also from the directive [Read]:

- An overdraft over its approved limit, or inactive, for 30 days or more is special mention.
- A bank can classify a loan as non-performing **before** any day count if full repayment looks unlikely without seizing collateral.
- If a loan making up 20% or more of a borrower's total becomes non-performing, their other loans at that bank do too.

I did not check which rules apply to microfinance institutions for classification.

## 6. Wider conditions in 2026

- Press reports say the National Bank removed the bank credit growth cap in July 2026 and set the policy rate at 16%. Timing conflicts with IMF planning. [Search]
- Reported non-performing loans were 3.6% in December 2025. [Search]
- Microfinance institutions report a funding squeeze. [Search]

## 7. The interim: a bank's salary advances

### What real lenders offer

| Product | Size | Term | Fee | Source |
|---|---|---|---|---|
| Siinqee salary loan, with Ethio telecom | Up to 5 months' salary, at most 1 million birr | 14 months | Not stated | [Read], April 2025 |
| Awash salary loan (Tila) | Up to 6 months' salary, at most 1 million birr | 16 months | Not stated | [Read], November 2025 |
| CBE salary-based credit (Adrash) | Half a month to 4 months' salary | 2 to 12 months | 8% (half month) to 21% (4 months) | [Search], source page not confirmed |

Siinqee and Awash lend to private and public employees whose salary passes through telebirr or the bank. [Read] One informal source says telebirr lenders debit repayments directly from the salary. [Search] None of the pages read says how repayment is collected, what the employer provides, or what happens when it is late. Unpaid or delayed salaries are reported in several regions. [Search]

### Our design [Assumption]

A small fictional bank lends a few months' salary to employees of partner employers. Each month the employer sends a payroll file, salaries reach the bank, and the instalment is deducted.

**Copies of what a borrower owes**

1. Loan system
2. Account record (salary in, instalment out)
3. Employer's payroll deduction file
4. Payment switch or wallet settlement file
5. Collections list, built overnight
6. Credit bureau report
7. Owner's daily report

**Candidate failures** (ideas to test, not reported incidents)

| Failure | First sign | Costly move |
|---|---|---|
| An employer's changed payroll file is read wrongly | More instalments marked missed | Debit accounts again from the collections list |
| Due dates stay on an old payday calendar | **Same:** more instalments marked missed | Send every one of them to collectors |
| Repeated payment notices counted twice, building over weeks | Money out on loan falls faster than cash arrives | Lend more on the freed limits |

**Limit from the brief:** the lender is fictional, small, and not a bank's business credit desk. A grader could still read "small lender" as a non-bank.

### How it carries into the credit desk [Assumption]

| Banking idea | Salary advance component | Credit desk use |
|---|---|---|
| Which record is right | Loan system against account and payroll file | Borrower's file against account statement |
| Shared payer | One employer pays many borrowers | Several businesses wait for one payer |
| Concentration | Exposure to one employer's staff | SBB/87 borrower and group limit |
| Early warning | Missed or partial deductions | Cash flow weakening on the statement |
| Safe action | Hold and reconcile before debiting | Check funds and limits outside the model before setting a limit |

For the agent, the same three habits apply: compare two sources before believing a number, trace who depends on the same payer, and let code block any action that breaks a limit.

## 8. What this means for the credit desk

The game's handbook decides the desk's rules. Real practice gives questions to ask of it: [Assumption]

- Does it use days past due or limit breaches as warning signs, as SBB/90 does?
- Does it treat economic dependence as a connected group, or only shared owners?
- Does it recognise "unlikely to pay" before a payment is missed?
- Does undrawn headroom count towards the 25% limit, as it does in SBB/87?

## 9. Not established

- Current down payment, phone prices and device loan default rates
- Whether an independent microfinance institution finances phones with a lock app today
- How long wallet, bank and switch records take to agree on an ordinary day
- Reconciliation and collections practice inside Ethiopian lenders
- Debt collection rules

For the interim, set these as stated assumptions on the *Who and what is outside* page where they affect a scenario. Someone who has used telebirr device finance could confirm the flow quickly.

## Sources

- [Ethiopian Business Review: telebirr micro-loans](https://ethiopianbusinessreview.net/telebirr-micro-loans-more-than-double-to-nearly-55-billion-birr/)
- [Addis Insight: telebirr lending and complaints](https://addisinsight.net/2025/08/01/telebirr-lent-13-2-billion-birr-in-one-year-but-borrowers-say-theyre-paying-the-price/)
- [Birr Metrics: Dashen takes defaults to court](https://birrmetrics.com/dashen-takes-the-fight-against-digital-loan-defaults-to-court/)
- [Ethio telecom: device finance](https://www.ethiotelecom.et/telebirr/devicefinance/)
- [Fintech News: instant payment network](https://fintechnews.ae/30227/fintech-africa/ethiopia-national-instant-payment-ethioswitch/)
- [NBE: draft National Digital Payments Strategy 2026–2030](https://nbe.gov.et/wp-content/uploads/2025/12/NATIONAL_DIGITAL_PAYMENT_STRATEGY_2026-2030_Draft_Document.pdf)
- [NBE: large exposures directive SBB/87](https://nbe.gov.et/wp-content/uploads/2024/06/SBB872024LARGE-EXPOSURES-DIRECTIVE.pdf)
- [NBE: asset classification directive SBB/90](https://nbe.gov.et/wp-content/uploads/2024/06/SBB902024-ASSET-CLASSIFICATION-AND-PROVISIONING.pdf)
- [Addis Insight: wallet directive changes](https://addisinsight.net/2025/05/27/national-bank-of-ethiopia-issues-new-directive-to-strengthen-digital-payment-ecosystem/)
- [DreamTech: Ethiopian fintech guide](https://dreamtech.et/guides/fintech-companies-in-ethiopia)
- [Capital: microfinance and digitisation](https://capitalethiopia.com/2026/04/05/microfinance-must-go-digital-or-face-irrelevance/)
- [Addis Fortune: Awash salary loan](https://addisfortune.news/awash-bank-launches-new-salary-loan-service)
- [StockMarket.et: Awash Tila launch](https://www.stockmarket.et/awash-bank-and-ethio-telecom-launch-tila-digital-lending-savings-and-device-financing-services/)
- [StockMarket.et: Siinqee salary loan](https://www.stockmarket.et/ethio-telecom-and-siinqee-bank-partner-to-launch-new-digital-financial-services-and-device-financing/)
