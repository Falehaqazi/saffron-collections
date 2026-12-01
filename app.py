import io
from pathlib import Path

import pandas as pd
import streamlit as st

import engine

st.set_page_config(page_title="Saffron Valley Foods: November collections", layout="wide")
D = Path(__file__).parent / "data"

st.title("Saffron Valley Foods: November collections and receivables")
st.caption("Read-only. This page never moves money and never posts to Tally. It shows what each bank credit pays "
           "and who owes what as of 30 Nov 2026, for your team to review.")

with st.sidebar:
    st.header("Inputs")
    st.write("The page runs on the files your team sent. Upload a newer file here and every table updates. "
             "No code change needed.")
    up = {
        "tally": st.file_uploader("Sales register (Tally export, CSV)", type="csv"),
        "branch": st.file_uploader("Branch invoices not yet in Tally (CSV)", type="csv"),
        "customers": st.file_uploader("Customer master (CSV)", type="csv"),
        "credit_notes": st.file_uploader("Credit notes (CSV)", type="csv"),
        "northstar": st.file_uploader("Northstar statement(s) (CSV, one or more)", type="csv", accept_multiple_files=True),
        "coastal_pdf": st.file_uploader("Coastal collections statement (PDF)", type="pdf"),
        "vendors": st.file_uploader("Vendor master (CSV)", type="csv"),
        "bills": st.file_uploader("Open vendor bills (CSV)", type="csv"),
    }

defaults = {
    "tally": D / "sales_register_tally_export.csv",
    "branch": D / "nagpur_branch_invoices.csv",
    "customers": D / "customer_master.csv",
    "credit_notes": D / "credit_notes.csv",
    "northstar": [D / "northstar_bank_current_ac_01-27nov2026.csv", D / "northstar_28-30nov_from_meera_email.csv"],
    "coastal_pdf": D / "coastal_bank_collections_nov2026.pdf",
    "vendors": D / "vendor_master.csv",
    "bills": D / "ap_open_bills.csv",
}
files = {}
for k, v in defaults.items():
    u = up.get(k)
    if k == "northstar":
        files[k] = [io.BytesIO(f.getvalue()) for f in u] if u else v
    else:
        files[k] = io.BytesIO(u.getvalue()) if u else v

res = engine.run(files)
m, ageing, inv = res["matches"], res["ageing"], res["invoices"]
credits = m.drop_duplicates(subset=["bank", "bank_ref"])
cust_receipts = credits[~credits["status"].isin(["Not a customer receipt"])]
need = m[m["status"].str.startswith("Needs") | m["status"].str.contains("confirm|short|fix|Bounced")]

ar = ageing["Open"].sum()
unapplied = res["unapplied"]["adjustment_amount"].sum()
overdue = ageing[ageing["Days Past Due"] > 0]["Open"].sum()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Customers owe us (30 Nov)", f"Rs {ar:,.0f}")
c2.metric("Of which overdue", f"Rs {overdue:,.0f}")
c3.metric("Unapplied customer money", f"Rs {unapplied:,.0f}", help="Received but not tied to an open invoice (duplicate payment). Needs a decision.")
c4.metric("Bank credits needing a person", f"{need.drop_duplicates(subset=['bank','bank_ref']).shape[0]} of {len(credits)}")

disputed = ageing[ageing["Notes"].str.contains("not approved")]["Open"].sum()
unknown = ageing[ageing["Customer Code"] == "NEW"]["Open"].sum()
direction = "lower" if ar < 1_540_000 else "higher"
parts = [f"Your team's figure was about Rs 15.4 lakh. From the bank statements, customers owe **Rs {ar:,.0f}**, which is {direction}."]
if unapplied:
    parts.append(f"Rs {unapplied:,.0f} of customer money is sitting unapplied (net Rs {ar - unapplied:,.0f} if it is applied).")
if disputed:
    parts.append(f"Rs {disputed:,.0f} is disputed (credit note not approved).")
if unknown:
    parts.append(f"Rs {unknown:,.0f} is owed by customers who are not in the customer master.")
st.info(" ".join(parts))

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Every November bank credit", "Who owes what (ageing)",
                                         "Distributors to watch", "Friday payment run (proposal)", "Data problems found"])

with tab1:
    st.subheader("Every credit in both banks, 1 to 30 November")
    status_filter = st.multiselect("Show", sorted(m["status"].unique()), default=sorted(m["status"].unique()))
    show = m[m["status"].isin(status_filter)][["bank", "txn_date", "bank_ref", "narration", "amount", "customer",
                                                "invoice_no", "applied_amount", "adjustment_type", "adjustment_amount",
                                                "status", "confidence", "reason"]]
    st.dataframe(show, width="stretch", hide_index=True)
    st.markdown("**Needs a person** means the money is real but something about it needs a decision "
                "(duplicate payment, wrong invoice quoted, unearned discount, unapproved credit note). "
                "Nothing here is posted anywhere; your team posts in Tally after checking.")
    st.download_button("Download matches.csv", m.to_csv(index=False), "matches.csv")

with tab2:
    st.subheader("Open invoices as of 30 November 2026")
    piv = ageing.pivot_table(index="Customer", columns="Bucket", values="Open", aggfunc="sum", fill_value=0)
    order = [b for b in ["Not yet due", "1-30 days overdue", "31-60 days overdue", "61-90 days overdue", "90+ days overdue"] if b in piv.columns]
    piv = piv[order]
    piv["Total"] = piv.sum(axis=1)
    st.dataframe(piv.sort_values("Total", ascending=False).style.format("{:,.0f}"), width="stretch")
    cols = ["Customer Code", "Customer", "Invoice No", "Source", "Date", "Credit Days", "Due Date", "Correct Total",
            "Received", "CN Applied", "TDS", "Discount", "Open", "Days Past Due", "Bucket", "Notes"]
    st.dataframe(ageing[cols], width="stretch", hide_index=True)
    st.caption("Shree Balaji has two customer records with the same GSTIN. They are one legal entity, so both are "
               "booked to C01 at 30 credit days (the original terms). The 45-day record was added by sales without approval.")
    st.download_button("Download ageing.csv", ageing[cols].to_csv(index=False), "ageing.csv")

with tab3:
    st.subheader("Which distributors to stop supplying from Monday")
    st.write("A suggestion for you and sales to decide on, not an automatic block.")
    st.dataframe(engine.watchlist(res), width="stretch", hide_index=True)

with tab4:
    run, meta = engine.payment_run(files, res)
    st.subheader(f"Proposed vendor payments for Friday {meta['pay_date']:%d %b %Y}")
    st.warning("Proposal only. Nothing is paid from here. Someone approves this list and pays from the bank portal.")
    a, b, c = st.columns(3)
    a.metric("Northstar balance (30 Nov)", f"Rs {meta['northstar_balance']:,.0f}")
    b.metric("Can go out (keeping Rs 10 lakh)", f"Rs {meta['cash_available']:,.0f}")
    c.metric("Proposed this run", f"Rs {meta['total_proposed']:,.0f}")
    st.dataframe(run, width="stretch", hide_index=True)
    st.download_button("Download friday_payment_run.csv", run.to_csv(index=False), "friday_payment_run.csv")

with tab5:
    st.subheader("Problems in the source files")
    for invno, msg in res["inv_issues"]:
        st.write(f"- **{invno}**: {msg}")
    st.write("- **B-503** (Nashik, Rs 2,86,000) and **B-512** (Kisan, Rs 1,90,000) are still in the open bills file but were already paid in November.")
    st.write("- **B-508 / B-509**: the same Deccan Logistics invoice DL/1187 entered twice.")
    st.write("- **Sharma Packaging**: bank account change requested from a misspelt domain (sharma-packagng.in). Treat as possible fraud until confirmed by phone.")
    st.write("- **Vendor master**: MSME status was 'Unknown' for Nashik Spice Mills and Sharma Packaging. Both are MSME (confirmed by Meera, 1 Dec).")
    st.write("- **Customer master**: Shree Balaji Traders exists twice (C01 and C13) with the same GSTIN and different credit days.")
    for _, c in res["unapproved_cn"].iterrows():
        st.write(f"- **{c['CN No']}** against {c['Against Invoice']} (Rs {c['Amount']:,.0f}) has no approver, so it is ignored.")
