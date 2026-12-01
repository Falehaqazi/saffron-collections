# How I used AI

I used an AI assistant heavily, as the brief allowed.

**What the AI did**
- Read all the input files and found the patterns that matter: the duplicate INV-1027 row, the Konkan
  three-invoice payment, the bounced cheque pair, Patil's duplicate payment, the bills already paid in
  November, the misspelt Sharma Packaging domain and the NGP-0089 arithmetic error.
- Wrote the code in `engine.py`, `app.py` and `make_outputs.py`, and tested it.
- Drafted the message to Meera, README.md and DECISIONS.md.

**What I did**
- Went through every decision in DECISIONS.md and the three CSVs before submitting, and kept or
  changed them. I can explain each one in the Loom.
- Deployed the page and recorded the Loom myself.

**Guardrails**
- The page is read-only. Nothing posts to a ledger or moves money.
- The figures in DECISIONS.md come from the code's outputs, not typed in by hand, and were re-checked
  against the CSVs.
