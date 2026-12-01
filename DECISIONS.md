# Decisions

Meera asked for five things by Wednesday. Four hours is not enough for all five, so I built the part
everything else depends on, and wrote down where I said no or not yet.

## What I built first, and why

**1. Matching every November bank credit to its invoice (both banks).** Every other question (what
customers owe, who to stop supplying, DSO) depends on knowing which invoice each rupee paid. If the
matching is wrong, every number after it is wrong.

**2. Who owes what as of 30 November.** This is the number going to the board, and Meera does not trust
the current one. It comes straight out of step 1.

**3. A distributor watchlist and a Friday payment proposal.** Both were cheap once 1 and 2 existed. They
are suggestions for a person to approve, not automatic actions.

Everything runs as one Streamlit page. The team uploads new files in the sidebar and every table
updates, with no code changes. The page never moves money and never writes to Tally.

## The answer to "who owes us what"

**Rs 12,51,390 as of 30 Nov**, not Rs 15.4 lakh, so it is lower, not higher, than the team's figure.
(It was Rs 13,56,390 until Meera approved Metro's CN-0042 on 1 Dec; see "Meera's second email" below.)
Inside that:

- Rs 21,000 is NGP-0090 to Wardha Kirana Stores. They are not in the customer master, and the GSTIN on
  the invoice has 14 characters, so it is invalid.
- Patil & Sons paid INV-1012 twice (6 Nov and 20 Nov). The second Rs 73,500 is unapplied credit. If it
  is applied to their open INV-1030, net receivables fall to Rs 11,77,890. Someone has to decide
  whether to refund it or apply it.

I could not rebuild the team's Rs 15.4 lakh without their working. Likely causes: the duplicate
INV-1027 row in the Tally export (Rs 63,000), receipts with no invoice number left unapplied (Konkan
Rs 1,40,000, Sai Krupa Rs 60,480, Rajhans Rs 27,300), and the Nagpur invoices missing from Tally.

## Matching rules (in the order they are tried)

1. Not a customer receipt: sweep transfers between our own accounts, bank interest, the GST refund.
2. Bounced cheque: Vidarbha's cheque 004512 was deposited on 7 Nov and returned on 9 Nov, so it nets to
   zero. Their NEFT on 28 Nov ("repay chq 004512") is what actually paid INV-0988.
3. Payer: by name in the narration (allowing Sri/Shree, & / AND), then by links in the customer master
   (Kaveri Holdings LLP is Kaveri Mart's group company; Ramesh Kulkarni is Om Sai's contact).
4. If an invoice number is quoted and it belongs to the payer, I compare amounts. Differences that are
   explained are settled: an approved credit note, TDS u/s 194Q at 0.1% of taxable value (Deccan), or
   the 2/10 early-payment discount if it was actually earned (Godavari).
5. If the quoted invoice belongs to someone else (Sai Krupa quoted INV-1043, which is Nandi's), I look
   for an open invoice of the payer with the same amount (INV-1034) and mark it "confirm".
6. If no invoice number is given, I try a single open invoice with the exact amount, then combinations
   of up to four (Konkan's Rs 1,40,000 = INV-1007 + 1008 + 1033 exactly).
7. Anything else goes to a person, with the reason written next to it.

Result: 26 credits. 17 matched cleanly (16 before Meera approved CN-0042). 4 matched but need a follow-up
(1 short-paid, 2 to confirm with the customer, 1 invoice to correct). 1 duplicate payment, 1 bounced cheque,
3 non-customer credits (interest, GST refund, sweep in). Nothing is silently forced.

## Where I said no, or not yet

- **"100% automatic, then post straight into Tally."** Not doing this. Seven of 26 credits needed
  judgement this month (a duplicate payment, a wrong invoice quoted, an unearned discount, an
  unapproved credit note that only cleared once Meera approved it, an invoice with wrong arithmetic). Posting those automatically would put
  errors into the books. The tool does the matching and explains each one. A person clicks through the
  exceptions and posts. Once a few months show the exceptions are rare and predictable, posting can be
  automated for high-confidence matches only.
- **"Make it run live on the bank API."** There is no spec yet. The tool takes the files the bank gives
  today. When the API exists, it replaces the upload step, and nothing else changes.
- **"Ignore the credit notes file."** Partly. Meera's own rule is that approved notes count. Two are
  approved (CN-0041, CN-0043) and explain real short payments, so I applied them. CN-0042 was unapproved
  until Meera approved it by email on 1 Dec; it is now applied.
- **"Cut DSO from 36 to 25 days by 31 Dec. Confirm you can deliver it."** I can't confirm that, and I
  don't think anyone honestly can. Over the last 90 days I get about 45 days by the standard method
  (receivables / average daily sales), so we may be measuring differently. Metro FreshMart alone is
  Rs 7.9 lakh of the Rs 12.5 lakh, on agreed 60-day terms. Software does not change agreed terms. What
  it can do: show overdue amounts daily, flag customers before dispatch, and chase the Rs 4.4 lakh that
  is actually overdue. I'd tell the board what we will do and what we will measure, not promise 25 days.
- **"Stop supplying from Monday" for specific distributors.** The page suggests a list. Sales and
  Meera decide. Suggested: Vidarbha (36 days overdue, bounced cheque in November) stop until cleared;
  Wardha Kirana hold until KYC; Metro escalate to Meera rather than auto-stop (key account, INV-1002
  is 34 days overdue).

## Friday payment run (proposal only)

Meera asked for three things that conflict: never pay late, take every discount, and stretch
everyone else to 60 days.

- **Stretching beyond agreed terms is paying late.** I schedule each bill for the last Friday on or
  before its agreed due date. That is the most we can stretch without breaking "never pay late".
- **MSME vendors must be paid within agreed terms and never beyond 45 days.** The MSMED Act charges
  interest from the due date, and section 43B(h) disallows the expense for tax if it is unpaid beyond
  45 days. Nashik Spice Mills and Sharma Packaging are MSME (Meera confirmed); Rathi is Micro.
- **Discounts are taken when the Friday date is inside the window.** Kisan B-515: 2% (Rs 4,800) if paid
  by 5 Dec, so it goes in this run.
- **Rs 10 lakh floor in Northstar.** Northstar was Rs 18,60,751 on 30 Nov, so up to Rs 8,60,751 can go
  out. The proposal is Rs 8,28,700, leaving Rs 10,32,051 in Northstar.

What the run catches:

- **B-503 (Nashik, Rs 2,86,000) and B-512 (Kisan, Rs 1,90,000) were already paid** on 15 Nov and 28
  Nov but are still in the open bills file. Paying them on Friday would have sent Rs 4.76 lakh twice.
- **B-508 and B-509** are the same Deccan Logistics invoice (DL/1187). Pay once.
- **B-510 Bharat Cartons** has no approver. Not paid.
- **B-513 Rathi:** the GRN shows 46 of 50 bags received. Pay Rs 69,000 and hold Rs 6,000 for a credit
  note. It is MSME and was due on 25 Nov, so it is already late. Pay first.
- **Sharma Packaging: pay B-506 (Rs 1,64,000) Friday, to the old account.** Their bank account was
  "changed" on 24 Nov by an email from sharma-packagng.in. The real domain is sharmapackaging.in. That is
  the classic invoice-fraud pattern, so the run pays the account on file before the change (ending 4410),
  not the new one (ending 9921). B-514 (Rs 98,000) is scheduled for 18 Dec, before its 21 Dec due date.
- **B-511 Nashik is due 2 Dec, two days before Friday.** Waiting for Friday makes it late. Release it
  on or before 2 Dec.

## Meera's second email (1 Dec, 5:35 PM), and what it changed

1. **CN-0042 approved.** I recorded her approval in `data/credit_notes.csv` (Approved By: Meera Iyer, by
   email 1 Dec). No code change: the page recalculated on its own. Metro's Rs 4,20,000 now clears INV-0995
   in full, receivables drop from Rs 13,56,390 to Rs 12,51,390, and overdue drops from Rs 5,46,630 to
   Rs 4,41,630. The approval should also be recorded in Tally, since an email is not an audit trail.
2. **"Pay Sharma today, using the new bank details."** Two parts, two answers.
   - Pay him: yes. He is MSME, B-506 was due on 26 Nov, and we genuinely owe Rs 1,64,000. It is now in
     Friday's run, first priority, and still fits above the Rs 10 lakh floor.
   - Today: the tool cannot, by design. It never moves money. If Meera wants it today, someone pays it
     from the bank portal now, to the old account.
   - New bank details: no. They came from sharma-packagng.in, a misspelt copy of the real domain, a week
     before the owner started chasing payment. The owner's call says we owe him money; it does not
     confirm the new account. Before using the new account, someone calls the owner back on a number we
     already have and reads him the last four digits. If he doesn't recognise the change, his email has
     been spoofed, and paying the new account would have sent Rs 1.64 lakh to a fraudster while he still
     stopped supplying.

## Assumptions (please correct any that are wrong)

- Ageing is as of 30 Nov 2026, by days past the due date (invoice date + credit days).
- Shree Balaji: C01 and C13 have the same GSTIN, so they are one customer. I used 30 days (the original
  record). The 45-day record was added by sales in October with no approval noted.
- NGP-0089's printed total (Rs 57,020) does not add up. Taxable + tax is Rs 55,020, which is exactly
  what Ganesh paid. I treat it as settled and flag that the branch must issue a corrected invoice.
- Om Sai: the Rs 14,750 UPI from "Ramesh K" plus the Rs 11,500 "balance INV1023" equal INV-1023
  exactly, so I treat the UPI as part of that invoice (marked "confirm").
- Customer TDS (Rs 250 + Rs 180) is treated as settled and needs claiming against Form 26AS.
- The Friday run uses the 30 Nov Northstar balance. Anything that moves the balance between now and
  Friday (salaries, other receipts) changes how much can go out.

## What I'd build next

1. An exceptions inbox: one screen where the team accepts or corrects each "needs a person" line,
   with the decision saved so the same pattern auto-matches next month.
2. Tally import file (XML) for accepted matches only, still reviewed before import.
3. Daily overdue alerts to sales before dispatch, which is the honest lever on DSO.
4. Vendor bank-detail changes: block payment automatically until a phone verification is recorded.
