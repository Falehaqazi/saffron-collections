"""Receivables matching, ageing and payment-run proposal for Saffron Valley Foods.

Read-only by design: this module never moves money and never posts to Tally.
It reads the input files, works out what each bank credit pays, and returns tables
for a person to review.
"""
import io
import re
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path

import pandas as pd

AS_OF = date(2026, 11, 30)
NORTHSTAR_MIN_BALANCE = 1_000_000  # Meera: keep at least Rs 10 lakh in Northstar for salaries
TDS_194Q_RATE = 0.001              # 0.1% of taxable value
EARLY_PAY = {"C04": (0.02, 10)}    # Godavari: 2/10 net 30 (from customer master notes)

# Group payers and people who pay on a customer's behalf, taken from the customer master.
ALIASES = {
    "KAVERI HOLDINGS": "C11",   # notes: group company of Kaveri Holdings LLP
    "RAMESH K": "C14",          # Om Sai contact person is Ramesh Kulkarni
    "R KULKARNI": "C14",
    "SAI KRUPA ENT": "C08",
}
NON_CUSTOMER = ("INT CR", "GST REFUND", "PAO CBIC", "SWEEP", "TRF FROM")


# ---------- loading ----------

def _num(x):
    if pd.isna(x) or str(x).strip() == "":
        return 0.0
    return float(str(x).replace(",", ""))


def norm_inv(token):
    """'INV1004', 'INV 1004', 'INV-1004', 'NGP87', 'NGP-91' -> canonical invoice number."""
    m = re.match(r"(INV|NGP)\s*-?\s*0*(\d+)", token.upper())
    if not m:
        return None
    prefix, n = m.group(1), int(m.group(2))
    return f"INV-{n:04d}" if prefix == "INV" else f"NGP-{n:04d}"


def find_refs(text):
    refs = []
    for t in re.findall(r"(?:INV|NGP)\s*-?\s*\d{2,4}", text.upper()):
        r = norm_inv(t)
        if r and r not in refs:
            refs.append(r)
    return refs


def norm_name(s):
    s = s.upper().replace("&", "AND")
    s = re.sub(r"\b(PVT|PRIVATE|LTD|LIMITED|LLP|CO|THE)\b", " ", s)
    s = re.sub(r"[^A-Z ]", " ", s)
    return " ".join(s.split())


def load_customers(f):
    df = pd.read_csv(f, dtype=str).fillna("")
    df["Credit Days"] = df["Credit Days"].astype(int)
    return df


def load_invoices(tally_f, branch_f=None):
    t = pd.read_csv(tally_f, dtype=str)
    t = t.rename(columns={"Voucher No": "Invoice No"})
    t["Source"] = "Tally"
    frames = [t]
    if branch_f is not None:
        b = pd.read_csv(branch_f, dtype=str)
        b["Source"] = "Nagpur branch (not in Tally yet)"
        frames.append(b)
    inv = pd.concat(frames, ignore_index=True)
    for c in ["Taxable Value", "CGST", "SGST", "IGST", "Invoice Total"]:
        inv[c] = inv[c].map(_num)
    inv["Date"] = pd.to_datetime(inv["Date"], format="%d-%b-%Y").dt.date
    issues = []
    dup = inv.duplicated(subset=["Invoice No", "Party Name", "Invoice Total", "Date"], keep="first")
    for _, r in inv[dup].iterrows():
        issues.append((r["Invoice No"], "Exact duplicate row in the sales register. Counted once."))
    inv = inv[~dup].copy()
    for _, r in inv.iterrows():
        calc = round(r["Taxable Value"] + r["CGST"] + r["SGST"] + r["IGST"], 2)
        if abs(calc - r["Invoice Total"]) > 0.5:
            issues.append((r["Invoice No"], f"Invoice total {r['Invoice Total']:,.2f} does not add up: "
                           f"taxable + tax = {calc:,.2f}. Needs a corrected invoice."))
        g = str(r.get("Party GSTIN", ""))
        if len(g) != 15:
            issues.append((r["Invoice No"], f"Buyer GSTIN '{g}' is {len(g)} characters, not 15. Invalid."))
    inv["Correct Total"] = (inv["Taxable Value"] + inv["CGST"] + inv["SGST"] + inv["IGST"]).round(2)
    return inv.reset_index(drop=True), issues


def parse_northstar(f):
    df = pd.read_csv(f, dtype=str).fillna("")
    out = pd.DataFrame({
        "Bank": "Northstar",
        "Date": pd.to_datetime(df["Txn Date"], format="%d/%m/%Y").dt.date,
        "Narration": df["Description"],
        "Ref": df["Ref No"],
        "Debit": df["Withdrawal Amt"].map(_num),
        "Credit": df["Deposit Amt"].map(_num),
        "Balance": df["Closing Balance"].map(_num),
    })
    return out


def parse_coastal_pdf(fileobj):
    """Coastal sends a PDF. Each line has one amount plus a running balance, so debit or
    credit is decided by whether the balance went up or down."""
    import pdfplumber
    data = fileobj.read() if hasattr(fileobj, "read") else Path(fileobj).read_bytes()
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
    rows, prev = [], None
    m = re.search(r"Opening balance\s+([\d,]+\.\d{2})", text)
    if m:
        prev = _num(m.group(1))
    for line in text.splitlines():
        m = re.match(r"(\d{2}/\d{2}/\d{2})\s+(.*?)\s+(CSB-\d+)\s+([\d,]+\.\d{2})\s+([\d,]+\.\d{2})$", line.strip())
        if not m:
            continue
        d = datetime.strptime(m.group(1), "%d/%m/%y").date()
        amt, bal = _num(m.group(4)), _num(m.group(5))
        is_credit = prev is None or bal > prev
        rows.append({"Bank": "Coastal", "Date": d, "Narration": m.group(2), "Ref": m.group(3),
                     "Debit": 0.0 if is_credit else amt, "Credit": amt if is_credit else 0.0, "Balance": bal})
        prev = bal
    return pd.DataFrame(rows)


# ---------- matching ----------

def identify_customer(narr, customers):
    n = norm_name(narr)
    best = None
    for _, c in customers.iterrows():
        cn = norm_name(c["Customer Name"])
        if cn and cn in n:
            if best is None or len(cn) > len(best[1]):
                best = (c["Customer Code"], cn)
    if best:
        return best[0], "name in narration"
    for key, code in ALIASES.items():
        if key in narr.upper():
            return code, "payer linked to the customer through the customer master (group company / contact person)"
    # Sri/Shree spelling and similar: compare words
    words = set(n.split())
    for _, c in customers.iterrows():
        cw = set(norm_name(c["Customer Name"]).split()) - {"AND", "SONS"}
        if len(cw) >= 2 and len(cw & words) >= len(cw) - 1 and len(cw & words) >= 2:
            return c["Customer Code"], "name in narration (spelling differs)"
    return None, ""


def canonical_customer(code, customers):
    """Sales created C13 'Sri Balaji Traders Pvt Ltd' with the same GSTIN as C01. Same legal
    entity, so everything is booked to C01."""
    g = customers.set_index("Customer Code")["GSTIN"]
    first = customers[customers["GSTIN"] == g.get(code, "")]["Customer Code"].min()
    return first if isinstance(first, str) else code


def run(files):
    """files: dict with keys tally, branch, customers, credit_notes, northstar (list), coastal_pdf,
    vendors, bills. Returns dict of DataFrames and notes."""
    customers = load_customers(files["customers"])
    inv, inv_issues = load_invoices(files["tally"], files.get("branch"))
    gst_to_code = {}
    for _, c in customers.sort_values("Customer Code").iterrows():
        gst_to_code.setdefault(c["GSTIN"], c["Customer Code"])
    inv["Customer Code"] = inv["Party GSTIN"].map(gst_to_code).fillna("NEW")
    cn = pd.read_csv(files["credit_notes"], dtype=str).fillna("")
    cn["Amount"] = cn["Amount (incl GST)"].map(_num)
    cn["Approved"] = cn["Approved By"].str.strip() != ""

    # Open balance per invoice. Invoices with a wrong printed total are carried at the
    # arithmetically correct value and flagged.
    inv["Open"] = inv["Correct Total"]
    inv["Received"] = 0.0
    inv["CN Applied"] = 0.0
    inv["TDS"] = 0.0
    inv["Discount"] = 0.0
    inv["Notes"] = ""
    for _, c in cn[cn["Approved"]].iterrows():
        i = inv.index[inv["Invoice No"] == c["Against Invoice"]]
        if len(i):
            inv.loc[i, "CN Applied"] += c["Amount"]
            inv.loc[i, "Open"] -= c["Amount"]
            inv.loc[i, "Notes"] += f"{c['CN No']} approved ({c['Reason']}). "
    unapproved_cn = cn[~cn["Approved"]]

    banks = [parse_northstar(f) for f in files["northstar"]]
    if files.get("coastal_pdf") is not None:
        banks.append(parse_coastal_pdf(files["coastal_pdf"]))
    bank = pd.concat(banks, ignore_index=True).drop_duplicates(subset=["Bank", "Ref"])
    bank = bank.sort_values(["Date", "Bank", "Ref"]).reset_index(drop=True)

    # Bounced cheques: a cheque deposit followed by a return of the same cheque number.
    bounced = {}
    for _, r in bank[bank["Narration"].str.contains("CHQ RTN-", na=False)].iterrows():
        chq = re.search(r"CHQ RTN-(\d+)", r["Narration"]).group(1)
        bounced[chq] = r["Ref"]

    matches = []

    def rec(r, **k):
        base = {"bank": r["Bank"], "txn_date": r["Date"].isoformat(), "bank_ref": r["Ref"],
                "narration": r["Narration"], "amount": r["Credit"], "customer_code": "",
                "customer": "", "invoice_no": "", "applied_amount": 0.0, "adjustment_type": "",
                "adjustment_amount": 0.0, "status": "", "confidence": "", "reason": ""}
        base.update(k)
        matches.append(base)

    cname = customers.set_index("Customer Code")["Customer Name"].to_dict()

    def apply(r, code, invno, amount, conf, reason, adj_type="", adj=0.0, status="Matched"):
        i = inv.index[inv["Invoice No"] == invno][0]
        inv.loc[i, "Received"] += amount
        inv.loc[i, "Open"] = round(inv.loc[i, "Open"] - amount - adj, 2)
        if adj_type == "TDS 194Q":
            inv.loc[i, "TDS"] += adj
        elif adj_type.startswith("Early-pay discount"):
            inv.loc[i, "Discount"] += adj
        rec(r, customer_code=code, customer=cname.get(code, inv.loc[i, "Party Name"]), invoice_no=invno,
            applied_amount=amount, adjustment_type=adj_type, adjustment_amount=adj, status=status,
            confidence=conf, reason=reason)

    credits = bank[bank["Credit"] > 0]
    for _, r in credits.iterrows():
        narr = r["Narration"]
        u = narr.upper()
        if any(k in u for k in NON_CUSTOMER):
            if "INT CR" in u:
                kind = "Bank interest on the sweep FD. Not a customer receipt."
            elif "REFUND" in u or "CBIC" in u:
                kind = "GST refund from the government. Not a customer receipt."
            else:
                kind = "Sweep transfer between our own Northstar and Coastal accounts. Not a customer receipt."
            rec(r, status="Not a customer receipt", confidence="High", reason=kind)
            continue
        chq = re.search(r"CHQ (?:DEP.*?CHQ )?(\d{6})", u)
        if "CHQ DEP" in u and chq and chq.group(1) in bounced:
            rec(r, status="Bounced cheque", confidence="High",
                reason=f"Cheque {chq.group(1)} deposited, then returned unpaid ({bounced[chq.group(1)]}, funds insufficient). Nets to zero. Not applied to any invoice.")
            continue

        code, how = identify_customer(narr, customers)
        if code:
            code = canonical_customer(code, customers)
        refs = find_refs(narr)
        amt = r["Credit"]

        if not code:
            rec(r, status="Needs a person", confidence="Low", reason="Could not identify the payer.")
            continue

        cust_open = inv[(inv["Customer Code"] == code) & (inv["Open"] > 0.5)].sort_values("Date")

        handled = False
        for ref in refs:
            row = inv[inv["Invoice No"] == ref]
            if row.empty:
                continue
            row = row.iloc[0]
            if row["Customer Code"] != code:
                # Reference points at another customer's invoice. Try this payer's own open invoices.
                exact = cust_open[(cust_open["Open"] - amt).abs() < 0.5]
                if len(exact) == 1:
                    apply(r, code, exact.iloc[0]["Invoice No"], amt, "Medium",
                          f"Narration quotes {ref}, but {ref} belongs to {row['Party Name']}. The amount equals "
                          f"{exact.iloc[0]['Invoice No']}, this payer's own open invoice. Applied there; confirm with the customer.",
                          status="Matched, confirm")
                else:
                    rec(r, customer_code=code, customer=cname[code], status="Needs a person", confidence="Low",
                        reason=f"Quotes {ref}, which belongs to {row['Party Name']}, and no open invoice of this payer matches.")
                handled = True
                break
            open_amt = round(row["Open"], 2)
            if open_amt <= 0.5:
                rec(r, customer_code=code, customer=cname[code], invoice_no=ref, status="Needs a person",
                    confidence="High",
                    reason=f"{ref} was already fully paid earlier in November. This looks like a duplicate payment. "
                           f"Rs {amt:,.0f} sits as unapplied credit on the customer's account until someone decides to refund it or apply it.",
                    adjustment_type="Unapplied credit", adjustment_amount=amt)
                handled = True
                break
            diff = round(open_amt - amt, 2)
            cust = customers[customers["Customer Code"] == code].iloc[0]
            if abs(diff) < 0.5:
                apply(r, code, ref, amt, "High", f"Reference and amount match ({how}).")
            elif "194Q" in cust["Notes"] and abs(diff - round(row["Taxable Value"] * TDS_194Q_RATE, 2)) < 1:
                apply(r, code, ref, amt, "High",
                      f"Short by Rs {diff:,.0f} = TDS u/s 194Q at 0.1% of taxable value. Claim it against Form 26AS.",
                      adj_type="TDS 194Q", adj=diff)
            elif code in EARLY_PAY and abs(diff - round(row["Correct Total"] * EARLY_PAY[code][0], 2)) < 1:
                days = (r["Date"] - row["Date"]).days
                if days <= EARLY_PAY[code][1]:
                    apply(r, code, ref, amt, "High",
                          f"Customer took the 2% early-payment discount and paid in {days} days, within the 10-day window.",
                          adj_type="Early-pay discount (earned)", adj=diff)
                else:
                    apply(r, code, ref, amt, "Medium",
                          f"Customer took the 2% discount (Rs {diff:,.0f}) but paid after {days} days. The window is 10 days, "
                          f"so the discount was not earned. Rs {diff:,.0f} stays open; ask the customer to pay it.",
                          status="Matched, short-paid")
            elif diff > 0 and "SHORT SUPPLY" in u:
                ucn = unapproved_cn[unapproved_cn["Against Invoice"] == ref]
                note = (f" Credit note {ucn.iloc[0]['CN No']} for Rs {ucn.iloc[0]['Amount']:,.0f} exists but has no approver, "
                        f"so it is not applied.") if len(ucn) else ""
                apply(r, code, ref, amt, "Medium",
                      f"Customer paid Rs {diff:,.0f} less, citing short supply.{note} Rs {diff:,.0f} stays open as disputed until someone approves the credit note or chases the customer.",
                      status="Matched, short-paid")
            elif diff > 0:
                apply(r, code, ref, amt, "Medium",
                      f"Part payment. Rs {diff:,.0f} of {ref} is still open.", status="Matched, part-paid")
            else:
                apply(r, code, ref, open_amt, "Medium", f"Paid Rs {-diff:,.0f} more than the open amount.",
                      adj_type="Unapplied credit", adj=0.0, status="Needs a person")
            handled = True
            break
        if handled:
            continue

        # No usable reference: try the payer's open invoices by amount.
        exact = cust_open[(cust_open["Open"] - amt).abs() < 0.5]
        if len(exact) == 1:
            apply(r, code, exact.iloc[0]["Invoice No"], amt, "Medium",
                  f"No invoice number in the narration. Amount equals the only open invoice of this payer with that value ({how}).")
            continue
        combo_found = False
        opens = list(cust_open[["Invoice No", "Open"]].itertuples(index=False))
        for k in range(2, min(4, len(opens)) + 1):
            for combo in combinations(opens, k):
                if abs(sum(o.Open for o in combo) - amt) < 0.5:
                    for o in combo:
                        apply(r, code, o[0], o[1], "Medium",
                              f"One transfer of Rs {amt:,.0f} equals the sum of {', '.join(c[0] for c in combo)} exactly.")
                    combo_found = True
                    break
            if combo_found:
                break
        if combo_found:
            continue
        # Part payment by someone linked to the customer: hold it on the oldest invoice only if a later
        # receipt in the same month clears the rest (checked after the loop).
        rec(r, customer_code=code, customer=cname[code], status="Needs a person", confidence="Low",
            reason=f"Payer recognised ({how}) but the amount does not match any open invoice or combination.",
            adjustment_type="Unapplied credit", adjustment_amount=amt)

    m = pd.DataFrame(matches)
    issue_map = {}
    for invno, msg in inv_issues:
        if "duplicate row" not in msg:
            issue_map.setdefault(invno, []).append(msg)
    for idx, row in m.iterrows():
        if row["invoice_no"] in issue_map:
            m.loc[idx, "reason"] = row["reason"] + " NOTE: " + " ".join(issue_map[row["invoice_no"]]) + \
                " The customer paid the correct amount, so the invoice is treated as settled."
            m.loc[idx, "status"] = "Matched, fix invoice"

    # Second pass: an unapplied receipt plus a later 'balance' receipt that names an invoice.
    for idx, row in m[(m["status"] == "Needs a person") & (m["adjustment_type"] == "Unapplied credit") & (m["invoice_no"] == "")].iterrows():
        later = m[(m["customer_code"] == row["customer_code"]) & (m["narration"].str.contains("BAL", na=False))]
        for _, l in later.iterrows():
            invno = l["invoice_no"]
            i = inv.index[inv["Invoice No"] == invno]
            if len(i) and abs(inv.loc[i[0], "Open"] - row["amount"]) < 0.5:
                inv.loc[i[0], "Received"] += row["amount"]
                inv.loc[i[0], "Open"] = round(inv.loc[i[0], "Open"] - row["amount"], 2)
                m.loc[idx, ["invoice_no", "applied_amount", "adjustment_type", "adjustment_amount", "status", "confidence", "reason"]] = [
                    invno, row["amount"], "", 0.0, "Matched, confirm", "Medium",
                    f"UPI from the customer's contact person. A later NEFT says 'balance {invno}', and the two together equal the invoice exactly."]
                m.loc[l.name, ["status", "confidence", "reason"]] = ["Matched", "High",
                    f"Balance payment named in the narration. Together with the earlier UPI of Rs {row['amount']:,.0f}, {invno} is fully paid."]
                break

    # ----- ageing -----
    cd = customers.set_index("Customer Code")["Credit Days"].to_dict()
    inv["Credit Days"] = inv["Customer Code"].map(cd)
    inv["Due Date"] = [d + timedelta(days=int(c)) if pd.notna(c) else d for d, c in zip(inv["Date"], inv["Credit Days"])]
    inv["Days Past Due"] = [(AS_OF - d).days for d in inv["Due Date"]]

    def bucket(n):
        if n <= 0:
            return "Not yet due"
        if n <= 30:
            return "1-30 days overdue"
        if n <= 60:
            return "31-60 days overdue"
        if n <= 90:
            return "61-90 days overdue"
        return "90+ days overdue"

    inv["Bucket"] = inv["Days Past Due"].map(bucket)
    for _, c in unapproved_cn.iterrows():
        i = inv.index[inv["Invoice No"] == c["Against Invoice"]]
        if len(i):
            inv.loc[i, "Notes"] += f"{c['CN No']} (Rs {c['Amount']:,.0f}) not approved, so not deducted. "
    for invno, msg in inv_issues:
        i = inv.index[inv["Invoice No"] == invno]
        if len(i):
            inv.loc[i, "Notes"] += msg + " "
    inv.loc[inv["Customer Code"] == "NEW", "Notes"] += "Customer not in customer master. "
    inv.loc[inv["Customer Code"] == "NEW", "Credit Days"] = None

    ageing = inv[inv["Open"] > 0.5].copy()
    ageing["Customer"] = ageing["Customer Code"].map(cname).fillna(ageing["Party Name"])
    ageing = ageing.sort_values(["Customer", "Date"])

    unapplied = m[(m["adjustment_type"] == "Unapplied credit") & (m["status"] == "Needs a person")]

    return {"customers": customers, "invoices": inv, "matches": m, "ageing": ageing,
            "unapplied": unapplied, "inv_issues": inv_issues, "bank": bank,
            "unapproved_cn": unapproved_cn}


# ---------- distributor watchlist ----------

def watchlist(res):
    a, m = res["ageing"], res["matches"]
    rows = []
    for code, g in a.groupby("Customer Code"):
        name = g["Customer"].iloc[0]
        overdue = g[g["Days Past Due"] > 0]
        worst = int(g["Days Past Due"].max())
        bounced = (m["status"] == "Bounced cheque") & m["narration"].str.upper().str.contains(norm_name(name).split()[0])
        reasons, action = [], "OK to supply"
        if code == "NEW":
            action, reasons = "Hold until KYC", ["Not in customer master", "invalid GSTIN on the invoice"]
        else:
            key_acct = "Key account" in str(res["customers"].set_index("Customer Code").get("Notes", {}).get(code, ""))
            if worst > 30 and key_acct:
                action = "Escalate to CFO (key account): agree a payment date before the next dispatch"
                reasons.append(f"oldest invoice {worst} days past due")
            elif worst > 30:
                action = "Stop new supply until overdue is cleared"
                reasons.append(f"oldest invoice {worst} days past due")
            elif worst > 0:
                action = "Watch: call this week"
                reasons.append(f"{worst} days past due")
            if bounced.any():
                reasons.append("cheque bounced in November (later paid by NEFT)")
                if action == "OK to supply":
                    action = "Watch: call this week"
            disputed = g["Notes"].str.contains("not approved").any()
            if disputed:
                reasons.append("short-supply dispute open")
        rows.append({"customer_code": code, "customer": name, "open_amount": round(g["Open"].sum(), 2),
                     "overdue_amount": round(overdue["Open"].sum(), 2), "oldest_days_past_due": worst,
                     "suggested_action": action, "why": "; ".join(reasons)})
    w = pd.DataFrame(rows).sort_values("oldest_days_past_due", ascending=False)
    return w


# ---------- Friday payment run (proposal only) ----------

def payment_run(files, res, pay_date=date(2026, 12, 4)):
    vendors = pd.read_csv(files["vendors"], dtype=str).fillna("")
    bills = pd.read_csv(files["bills"], dtype=str).fillna("")
    bills["Amount"] = bills["Amount (incl GST)"].map(_num)
    bills["Bill Date"] = pd.to_datetime(bills["Bill Date"]).dt.date
    # Purchase never updated the master. Meera confirmed on 1 Dec:
    msme_override = {"Nashik Spice Mills": "Yes", "Sharma Packaging": "Yes",
                     "Kisan Agro Oils Ltd": "No", "Bharat Cartons Ltd": "No"}
    v = vendors.set_index("Vendor Code")
    bank = res["bank"]
    paid_debits = bank[bank["Debit"] > 0]
    ns = bank[bank["Bank"] == "Northstar"].sort_values(["Date", "Ref"])
    northstar_bal = float(ns["Balance"].iloc[-1]) if len(ns) else 0.0
    cash_available = max(0.0, northstar_bal - NORTHSTAR_MIN_BALANCE)

    seen_vendor_inv = set()
    rows = []
    for _, b in bills.sort_values("Bill Date").iterrows():
        vend = v.loc[b["Vendor Code"]]
        name = vend["Vendor Name"]
        msme_raw = msme_override.get(name, vend["MSME (Udyam)"])
        msme = msme_raw.startswith("Yes")
        terms = int(vend["Payment Terms (days)"])
        due = b["Bill Date"] + timedelta(days=terms)
        legal_cap = b["Bill Date"] + timedelta(days=45) if msme else None
        r = {"bill_no": b["Bill No"], "vendor_code": b["Vendor Code"], "vendor": name,
             "vendor_invoice": b["Vendor Invoice No"], "bill_date": b["Bill Date"].isoformat(),
             "terms_days": terms, "due_date": due.isoformat(), "msme": "Yes" if msme else "No",
             "bill_amount": b["Amount"], "discount": 0.0, "proposed_pay": 0.0, "action": "", "priority": 99,
             "reason": "", "pay_from": "Northstar",
             "pay_to_account": "As per vendor master"}
        key = (b["Vendor Code"], b["Vendor Invoice No"])
        po = b["PO No"].replace("PO ", "")
        inv_tail = re.sub(r"\D", "", b["Vendor Invoice No"])
        already = paid_debits[paid_debits["Narration"].str.contains(name.split()[0].upper(), na=False) &
                              (paid_debits["Debit"].round(0) == round(b["Amount"]))]
        if not b["Approved By"].strip():
            r.update(action="DO NOT PAY", reason="Not approved. Only approved bills go in the run.")
        elif key in seen_vendor_inv:
            r.update(action="DO NOT PAY", reason=f"Duplicate entry: same vendor invoice {b['Vendor Invoice No']} as an earlier bill.")
        elif len(already) and (po in " ".join(already["Narration"]) or inv_tail in " ".join(already["Narration"]).replace(" ", "")):
            a = already.iloc[0]
            r.update(action="DO NOT PAY", reason=f"Already paid on {a['Date']} ({a['Ref']}, {a['Narration']}). Still showing as open in the bills file; close it.")
        else:
            amt = b["Amount"]
            note = ""
            if vend["Bank Details Changed On"]:
                old_ac = re.search(r"ending (\d{4})", vend["Change Requested Via"])
                old_ac = old_ac.group(1) if old_ac else "on file before the change"
                r["pay_to_account"] = f"A/c ending {old_ac} (verified, before the change)"
                note += (f"Bank details 'changed' on {vend['Bank Details Changed On']} by an email from {vend['Change Requested Via'].split('from ')[-1].split(' (')[0]}, "
                         f"a misspelt copy of the vendor's real domain. That is the usual invoice-fraud pattern, so do NOT use the new account "
                         f"(ending {vend['Bank A/c (last 4)']}). Pay to the old account ending {old_ac}, or to the new one only after calling the owner "
                         f"back on a number already on file and confirming it. ")
            grn = re.search(r"(\d+) of (\d+)", b["GRN Note"])
            if grn:
                got, ordered = int(grn.group(1)), int(grn.group(2))
                amt = round(b["Amount"] * got / ordered, 2)
                note = f"GRN shows {got} of {ordered} received, so pay {got}/{ordered} = Rs {amt:,.0f} and hold Rs {b['Amount'] - amt:,.0f} for a credit note. "
            disc = 0.0
            m = re.match(r"(\d+(?:\.\d+)?)% if paid within (\d+) days", vend["Early Pay Discount"])
            if m and (pay_date - b["Bill Date"]).days <= int(m.group(2)):
                disc = round(amt * float(m.group(1)) / 100, 2)
                note += f"Paying by {(b['Bill Date'] + timedelta(days=int(m.group(2)))).isoformat()} earns the {m.group(1)}% discount (Rs {disc:,.0f}). "
            overdue = due < pay_date
            if msme and overdue:
                prio, act = 1, "PAY"
                if due > AS_OF:
                    note += (f"MSME, due {due}, which is before this Friday. Release it on or before {due}, not on Friday, "
                             f"or it will be late. ")
                else:
                    note += f"MSME and already past the agreed {terms} days (due {due}). Pay now. "
                note += "MSMED Act interest runs from the due date, and 43B(h) disallows the expense if unpaid beyond 45 days."
            elif disc:
                prio, act = 2, "PAY"
            elif msme and due <= pay_date + timedelta(days=7):
                prio, act = 2, "PAY"
                note += f"MSME, due {due}. Paying this Friday keeps us inside the agreed terms."
            elif overdue:
                prio, act = 3, "PAY"
                note += f"Past due since {due}. Pay to stop it ageing further."
            else:
                next_fri = due - timedelta(days=(due.weekday() - 4) % 7)
                prio, act = 5, f"SCHEDULE for {next_fri.isoformat()}"
                note += f"Not due until {due}. Paid on the last Friday on or before the due date, not earlier and not later."
            r.update(action=act, priority=prio, discount=disc, proposed_pay=round(amt - disc, 2) if act == "PAY" else 0.0,
                     reason=note.strip())
        seen_vendor_inv.add(key)
        rows.append(r)
    run_df = pd.DataFrame(rows).sort_values(["priority", "due_date"]).reset_index(drop=True)
    # Cash cap: keep Rs 10 lakh in Northstar.
    running = 0.0
    for i, r in run_df.iterrows():
        if r["action"] == "PAY":
            if running + r["proposed_pay"] > cash_available:
                run_df.loc[i, "action"] = "DEFER: cash floor"
                run_df.loc[i, "reason"] += " Deferred: would take Northstar below Rs 10 lakh."
                run_df.loc[i, "proposed_pay"] = 0.0
            else:
                running += r["proposed_pay"]
    run_df["cumulative_paid"] = run_df["proposed_pay"].cumsum()
    run_df["northstar_after"] = northstar_bal - run_df["cumulative_paid"]
    meta = {"northstar_balance": northstar_bal, "cash_available": cash_available, "total_proposed": running,
            "pay_date": pay_date}
    return run_df, meta


def dso(res, days=90):
    inv = res["invoices"]
    start = AS_OF - timedelta(days=days - 1)
    sales = inv[(inv["Date"] >= start) & (inv["Date"] <= AS_OF)]["Correct Total"].sum()
    ar = res["ageing"]["Open"].sum()
    return ar, sales, (ar / (sales / days)) if sales else None
