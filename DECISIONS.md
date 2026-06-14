# DECISIONS

## Stack

Options considered: React/Node with a package manager, Django/Flask, or Python standard library.

Chosen: Python `http.server`, `sqlite3`, and vanilla frontend code. This avoids dependency installation, keeps the app easy to run, and makes the live review traceable.

## Database

Options considered: JSON file, browser storage, or relational database.

Chosen: SQLite. The assignment requires a relational DB, and SQLite is enough for a local/demo submission while keeping setup simple.

## Currency

Options considered: live exchange rates, user-supplied rates, or fixed documented rate.

Chosen: fixed USD 1 = INR 83.00. The assignment evaluates import handling, not market-data integration. A fixed rate is deterministic and auditable.

## Duplicate Handling

Options considered: auto-delete all duplicates, keep all rows, or report and apply narrow rules.

Chosen: report every duplicate decision. Exact/fuzzy duplicate Marina is skipped; Thalassa keeps the later row because the source note says the earlier row is wrong.

## Membership Windows

Options considered: infer only from split lists, hard-code assignment story, or require user correction.

Chosen: seed the membership windows from the assignment story, then report rows that conflict. This prevents Sam from owing March costs and removes Meera from April costs.

## Settlements

Options considered: treat payments as negative expenses or store separately.

Chosen: settlements have their own table and balance effect. This keeps expense history clean and matches the product request.

## Rounding

Options considered: floating point, integer paise, or Decimal.

Chosen: Python `Decimal` with half-up rounding to two decimals. It is explicit and easy to modify live.
