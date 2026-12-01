# Saffron Valley Foods: November collections and receivables

A read-only web page for the CFO. It shows every November credit in both banks (what it paid, what needs
a person, and why), who owes what as of 30 Nov 2026, a distributor watchlist and a proposed Friday vendor
payment run. It never moves money and never posts to Tally.

## Run it

```
pip install -r requirements.txt
streamlit run app.py
```

The page loads the files in `data/` by default. To use newer files, upload them in the sidebar. Every
table recalculates; no code changes needed.

To regenerate the CSVs: `python make_outputs.py`

## Files

| File | What it is |
|---|---|
| `engine.py` | Matching, ageing, watchlist and payment-run logic |
| `app.py` | The Streamlit page |
| `make_outputs.py` | Writes the three CSVs below from `data/` |
| `matches.csv` | One row per bank credit (or per invoice, when one credit pays several) |
| `ageing.csv` | Open invoices as of 30 Nov with due date, days past due and bucket |
| `friday_payment_run.csv` | Proposed payments for Fri 4 Dec, with the reason for every bill |
| `DECISIONS.md` | What I built first and why, what I pushed back on, assumptions |
| `AI_USE.md` | How AI was used |
| `data/` | Inputs as received, plus Northstar 28 to 30 Nov from Meera's email and the four Nagpur invoices typed from the PDFs |

## Inputs

- Tally sales register, customer master, credit notes, vendor master, open vendor bills (CSV)
- Northstar statement 1 to 27 Nov (CSV) plus 28 to 30 Nov (CSV, from Meera's email)
- Coastal collections statement (PDF, parsed directly; debit or credit is read from the running balance)
- Nagpur branch invoices NGP-0087, 0089, 0090, 0091 (PDF; 0091 is a scan, so all four were transcribed into
  `data/nagpur_branch_invoices.csv`, with the original PDFs kept for checking)

## Output columns

**matches.csv:** bank, txn_date, bank_ref, narration, amount, customer_code, customer, invoice_no,
applied_amount, adjustment_type, adjustment_amount, status, confidence, reason

**ageing.csv:** Customer Code, Customer, Invoice No, Source, Date, Credit Days, Due Date, Invoice Amount,
Received, CN Applied, TDS, Discount, Open, Days Past Due, Bucket, Notes

**friday_payment_run.csv:** bill_no, vendor_code, vendor, vendor_invoice, bill_date, terms_days, due_date,
msme, bill_amount, discount, proposed_pay, action, priority, reason, pay_from, cumulative_paid,
northstar_after
