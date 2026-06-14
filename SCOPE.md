# SCOPE

## Database Schema

- `users`: demo login identities.
- `groups`: expense groups with base currency.
- `group_memberships`: dated membership windows and roles.
- `expenses`: accepted expense rows after import policy decisions.
- `expense_splits`: per-person debt shares for each expense.
- `settlements`: payments between people, kept separate from expenses.
- `import_runs`: each CSV import summary.
- `import_anomalies`: row-level anomaly log with original value, resolved value, severity, and policy.

SQLite is used as the relational database.

## Import Policies And Anomalies

- Duplicate Marina dinner: detects fuzzy duplicate and skips the later duplicate.
- Thalassa dinner conflict: detects likely duplicate with different amount and keeps the later row because the note says Aisha's earlier entry was wrong.
- Settlement mixed into expenses: "Rohan paid Aisha back" is recorded as a settlement.
- Sam deposit share: recorded as a settlement/payment, not a shared expense.
- USD expenses/refunds: converted to INR at USD 1 = INR 83.00.
- Negative amount: treated as a refund and kept as a negative expense.
- Missing payer: quarantined/skipped because balances cannot be trusted without a payer.
- Missing currency: defaults to INR and reports the action.
- Amount formatting: removes commas/whitespace and rounds to paise.
- Three-decimal amount: rounded half up to two decimals.
- Lowercase/trailing/alias names: normalized to canonical names.
- `Priya S`: normalized to `Priya`.
- Slash dates: parsed as DD/MM/YYYY, the local convention for the assignment data.
- `Mar 14`: year inferred as 2026.
- `04/05/2026`: flagged as ambiguous and resolved as 2026-04-05 because the note and row order place it with April expenses.
- Percentages summing to 110%: normalized proportionally to 100%.
- Meera in April split list: removed because she moved out at the end of March.
- Guest participants: Dev and Kabir are kept with guest membership windows when explicitly present.
- Zero amount correction row: skipped because it has no financial effect and the note says it is a correction placeholder.
- Equal split with share details: explicit details win because they are more specific.

The application surfaces every detected issue in the `Import report` tab.
