# Spreetail Shared Expenses App

A small full-stack shared-expenses app for the Spreetail assignment. It uses a Python standard-library HTTP server, SQLite as the relational database, and a vanilla HTML/CSS/JS frontend.

## Features

- Demo login for Aisha, Rohan, Priya, Meera, Dev, Sam, and Kabir.
- Group membership windows, including Meera leaving after March and Sam joining in April.
- CSV import through the app without editing the source file.
- Import report for anomalies and the policy/action taken.
- Equal, unequal, percentage, and share split handling.
- USD to INR conversion at a documented fixed assignment rate.
- Expense-level split traceability.
- Settlement/payment recording separate from expenses.
- Group balance summary and recommended "who pays whom" settlement plan.

## Run Locally

```bash
cd /Users/soumyaranjanmohanty/Documents/Codex/2026-06-14/files-mentioned-by-the-user-expenses
python3 server.py
```

Open [http://localhost:8000](http://localhost:8000).

If port 8000 is busy:

```bash
PORT=8001 python3 server.py
```

Log in as `Aisha`, `Rohan`, `Priya`, `Meera`, `Dev`, or `Sam`. The demo password shown in the UI is `demo`.

## Import The Assignment CSV

1. Log in.
2. Open the `Import report` tab.
3. Choose `/Users/soumyaranjanmohanty/Downloads/expenses export.csv`.
4. Click `Import CSV`.
5. Review the generated anomaly report and then open `Overview` or `Expenses`.

The import resets the demo group expenses and settlements before loading the CSV so repeated tests are deterministic.

## AI Used

Built with OpenAI Codex as the implementation collaborator. See `AI_USAGE.md` for details.
