"""Writes matches.csv, ageing.csv and friday_payment_run.csv from the files in data/."""
from pathlib import Path
import engine
D = Path(__file__).parent / "data"
files = {"tally": D/"sales_register_tally_export.csv", "branch": D/"nagpur_branch_invoices.csv",
         "customers": D/"customer_master.csv", "credit_notes": D/"credit_notes.csv",
         "northstar": [D/"northstar_bank_current_ac_01-27nov2026.csv", D/"northstar_28-30nov_from_meera_email.csv"],
         "coastal_pdf": D/"coastal_bank_collections_nov2026.pdf", "vendors": D/"vendor_master.csv", "bills": D/"ap_open_bills.csv"}
res = engine.run(files)
res["matches"].to_csv("matches.csv", index=False)
cols = ["Customer Code", "Customer", "Invoice No", "Source", "Date", "Credit Days", "Due Date", "Correct Total",
        "Received", "CN Applied", "TDS", "Discount", "Open", "Days Past Due", "Bucket", "Notes"]
a = res["ageing"][cols].rename(columns={"Correct Total": "Invoice Amount"})
a.to_csv("ageing.csv", index=False)
run, meta = engine.payment_run(files, res)
run.to_csv("friday_payment_run.csv", index=False)
print("AR", a["Open"].sum(), "| run", meta)
