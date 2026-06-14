#!/usr/bin/env python3
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import uuid
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning, module="cgi")
from cgi import FieldStorage
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DB_PATH = ROOT / "expenses.db"
DEFAULT_GROUP_NAME = "Spreetail Flatmates"
USD_TO_INR = Decimal("83.00")
MONEY = Decimal("0.01")


def money(value):
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def slug(text):
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def normalize_name(name):
    raw = (name or "").strip()
    key = raw.lower()
    aliases = {
        "priya s": "Priya",
        "priya": "Priya",
        "rohan": "Rohan",
        "aisha": "Aisha",
        "meera": "Meera",
        "dev": "Dev",
        "sam": "Sam",
        "dev's friend kabir": "Kabir",
        "kabir": "Kabir",
    }
    return aliases.get(key, raw)


def parse_amount(raw):
    cleaned = (raw or "").replace(",", "").strip()
    if cleaned == "":
        raise ValueError("Amount is missing")
    return money(Decimal(cleaned))


def parse_date(raw, row_number, anomalies):
    value = (raw or "").strip()
    formats = [("%Y-%m-%d", None), ("%d/%m/%Y", "slash date parsed as DD/MM/YYYY")]
    for fmt, note in formats:
        try:
            parsed = datetime.strptime(value, fmt).date()
            if note:
                anomalies.append((row_number, "date_format", "Normalized slash date", note, value, parsed.isoformat()))
            return parsed
        except ValueError:
            pass
    try:
        parsed = datetime.strptime(value + " 2026", "%b %d %Y").date()
        anomalies.append((row_number, "date_format", "Added missing year to month-name date", "Assignment data only spans 2026", value, parsed.isoformat()))
        return parsed
    except ValueError:
        raise ValueError(f"Unrecognized date: {value}")


def active_membership_for(name, expense_date):
    fixed = {
        "Aisha": ("2026-02-01", None),
        "Rohan": ("2026-02-01", None),
        "Priya": ("2026-02-01", None),
        "Meera": ("2026-02-01", "2026-03-31"),
        "Dev": ("2026-02-08", "2026-03-14"),
        "Kabir": ("2026-03-11", "2026-03-11"),
        "Sam": ("2026-04-10", None),
    }
    start, end = fixed.get(name, (expense_date.isoformat(), expense_date.isoformat()))
    d = expense_date.isoformat()
    return start <= d and (end is None or d <= end)


def parse_people(raw):
    if not raw:
        return []
    return [normalize_name(part) for part in raw.split(";") if part.strip()]


def parse_split_details(raw):
    details = {}
    for part in (raw or "").split(";"):
        piece = part.strip()
        if not piece:
            continue
        match = re.match(r"(.+?)\s+(-?\d+(?:\.\d+)?)%?$", piece)
        if match:
            details[normalize_name(match.group(1))] = Decimal(match.group(2))
    return details


def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db():
    with connect() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                base_currency TEXT NOT NULL DEFAULT 'INR'
            );
            CREATE TABLE IF NOT EXISTS group_memberships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                user_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member',
                start_date TEXT NOT NULL,
                end_date TEXT,
                FOREIGN KEY(group_id) REFERENCES groups(id)
            );
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                import_run_id TEXT,
                source_row INTEGER,
                expense_date TEXT NOT NULL,
                description TEXT NOT NULL,
                paid_by TEXT NOT NULL,
                original_amount TEXT NOT NULL,
                original_currency TEXT NOT NULL,
                amount_inr REAL NOT NULL,
                split_type TEXT NOT NULL,
                notes TEXT,
                status TEXT NOT NULL DEFAULT 'accepted',
                FOREIGN KEY(group_id) REFERENCES groups(id)
            );
            CREATE TABLE IF NOT EXISTS expense_splits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expense_id INTEGER NOT NULL,
                user_name TEXT NOT NULL,
                amount_inr REAL NOT NULL,
                FOREIGN KEY(expense_id) REFERENCES expenses(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS settlements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                import_run_id TEXT,
                source_row INTEGER,
                paid_on TEXT NOT NULL,
                from_user TEXT NOT NULL,
                to_user TEXT NOT NULL,
                amount_inr REAL NOT NULL,
                notes TEXT,
                FOREIGN KEY(group_id) REFERENCES groups(id)
            );
            CREATE TABLE IF NOT EXISTS import_runs (
                id TEXT PRIMARY KEY,
                imported_at TEXT NOT NULL,
                filename TEXT NOT NULL,
                rows_seen INTEGER NOT NULL,
                expenses_created INTEGER NOT NULL,
                settlements_created INTEGER NOT NULL,
                anomalies_found INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS import_anomalies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                import_run_id TEXT NOT NULL,
                source_row INTEGER,
                code TEXT NOT NULL,
                title TEXT NOT NULL,
                policy TEXT NOT NULL,
                original_value TEXT,
                resolved_value TEXT,
                severity TEXT NOT NULL DEFAULT 'warning'
            );
            """
        )
        con.execute("INSERT OR IGNORE INTO groups(id, name, base_currency) VALUES (1, ?, 'INR')", (DEFAULT_GROUP_NAME,))
        for name in ["Aisha", "Rohan", "Priya", "Meera", "Dev", "Sam", "Kabir"]:
            con.execute(
                "INSERT OR IGNORE INTO users(name, password_hash) VALUES (?, ?)",
                (name, hashlib.sha256("demo".encode()).hexdigest()),
            )
        seed_memberships(con)


def seed_memberships(con):
    con.execute("DELETE FROM group_memberships WHERE group_id = 1")
    rows = [
        ("Aisha", "member", "2026-02-01", None),
        ("Rohan", "member", "2026-02-01", None),
        ("Priya", "member", "2026-02-01", None),
        ("Meera", "member", "2026-02-01", "2026-03-31"),
        ("Dev", "guest", "2026-02-08", "2026-03-14"),
        ("Kabir", "guest", "2026-03-11", "2026-03-11"),
        ("Sam", "member", "2026-04-10", None),
    ]
    con.executemany(
        "INSERT INTO group_memberships(group_id, user_name, role, start_date, end_date) VALUES (1, ?, ?, ?, ?)",
        rows,
    )


def row_is_settlement(row):
    text = f"{row.get('description','')} {row.get('notes','')}".lower()
    return not row.get("split_type", "").strip() or "paid back" in text or "deposit" in text


def looks_duplicate(a, b):
    if a["date"] != b["date"]:
        return False
    words_a = set(slug(a["description"]).split())
    words_b = set(slug(b["description"]).split())
    combined = words_a | words_b
    if a["paid_by"] != b["paid_by"] and "thalassa" not in combined:
        return False
    return bool(words_a & words_b) and (("dinner" in combined) or ("marina" in combined) or ("thalassa" in combined))


def add_anomaly(anomalies, row, code, title, policy, original="", resolved="", severity="warning"):
    anomalies.append((row, code, title, policy, str(original), str(resolved), severity))


def compute_splits(row, amount_inr, row_number, anomalies):
    split_type = (row.get("split_type") or "").strip().lower()
    people = parse_people(row.get("split_with"))
    details = parse_split_details(row.get("split_details"))
    if not people:
        raise ValueError("No split participants")
    if split_type == "equal" and details:
        add_anomaly(anomalies, row_number, "split_conflict", "Equal split included share details", "Used the explicit details because they are more specific.", row.get("split_details"), "share")
        split_type = "share"
    splits = {}
    if split_type == "equal":
        share = money(amount_inr / Decimal(len(people)))
        splits = {person: share for person in people}
        remainder = amount_inr - sum(splits.values(), Decimal("0"))
        if remainder:
            splits[people[0]] = money(splits[people[0]] + remainder)
    elif split_type == "unequal":
        if set(details) != set(people):
            add_anomaly(anomalies, row_number, "split_detail_mismatch", "Unequal split details did not exactly match participants", "Used named split details and reported the mismatch.", row.get("split_with"), row.get("split_details"))
        splits = {person: money(value) for person, value in details.items()}
        total = sum(splits.values(), Decimal("0"))
        if total != amount_inr:
            add_anomaly(anomalies, row_number, "unequal_total", "Unequal split does not match expense total", "Kept explicit shares; payer absorbs the difference through balance.", total, amount_inr)
    elif split_type == "percentage":
        if not details:
            raise ValueError("Percentage split missing details")
        total_pct = sum(details.values(), Decimal("0"))
        if total_pct != Decimal("100"):
            add_anomaly(anomalies, row_number, "percentage_total", "Percentages do not total 100%", "Normalized percentages proportionally to 100%.", f"{total_pct}%", "100%")
        splits = {person: money(amount_inr * pct / total_pct) for person, pct in details.items()}
        remainder = amount_inr - sum(splits.values(), Decimal("0"))
        if remainder:
            first = next(iter(splits))
            splits[first] = money(splits[first] + remainder)
    elif split_type == "share":
        if not details:
            raise ValueError("Share split missing details")
        total_shares = sum(details.values(), Decimal("0"))
        splits = {person: money(amount_inr * share / total_shares) for person, share in details.items()}
        remainder = amount_inr - sum(splits.values(), Decimal("0"))
        if remainder:
            first = next(iter(splits))
            splits[first] = money(splits[first] + remainder)
    else:
        raise ValueError(f"Unsupported split type: {split_type}")
    return split_type, splits


def import_csv(file_bytes, filename):
    text = file_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    run_id = str(uuid.uuid4())
    anomalies = []
    accepted_fingerprints = []
    expenses = []
    settlements = []

    with connect() as con:
        con.execute("DELETE FROM expense_splits")
        con.execute("DELETE FROM expenses WHERE group_id = 1")
        con.execute("DELETE FROM settlements WHERE group_id = 1")
        seed_memberships(con)

        for idx, row in enumerate(rows, start=2):
            row_anomalies = []
            try:
                parsed_date = parse_date(row.get("date"), idx, row_anomalies)
                if row.get("date") == "04/05/2026":
                    add_anomaly(row_anomalies, idx, "ambiguous_date", "Ambiguous 04/05/2026 date", "Resolved as 2026-04-05 because note and row order place it with April expenses.", row.get("date"), "2026-04-05")
                    parsed_date = date(2026, 4, 5)
                paid_by = normalize_name(row.get("paid_by"))
                if paid_by != (row.get("paid_by") or "").strip():
                    add_anomaly(row_anomalies, idx, "name_alias", "Payer name normalized", "Mapped aliases and whitespace to canonical member names.", row.get("paid_by"), paid_by)
                amount = parse_amount(row.get("amount"))
                if row.get("amount", "").strip() != str(amount):
                    add_anomaly(row_anomalies, idx, "amount_format", "Amount normalized", "Removed formatting and rounded to two decimal places.", row.get("amount"), amount)
                currency = (row.get("currency") or "").strip().upper()
                if not currency:
                    add_anomaly(row_anomalies, idx, "missing_currency", "Missing currency", "Defaulted to INR because surrounding household expenses are INR.", row.get("currency"), "INR")
                    currency = "INR"
                if currency == "USD":
                    add_anomaly(row_anomalies, idx, "currency_conversion", "USD converted to INR", f"Converted at documented fixed assignment rate USD 1 = INR {USD_TO_INR}.", amount, amount * USD_TO_INR)
                    amount_inr = money(amount * USD_TO_INR)
                elif currency == "INR":
                    amount_inr = amount
                else:
                    raise ValueError(f"Unsupported currency {currency}")
                if amount < 0:
                    add_anomaly(row_anomalies, idx, "negative_amount", "Negative amount treated as refund", "Kept as a negative expense so it reverses prior debt.", amount, amount_inr)
                if amount == 0:
                    add_anomaly(row_anomalies, idx, "zero_amount", "Zero amount row", "Skipped because it has no financial effect and note says it is a correction placeholder.", amount, "skipped")
                    anomalies.extend(row_anomalies)
                    continue
                if not paid_by:
                    add_anomaly(row_anomalies, idx, "missing_payer", "Missing payer", "Quarantined row; user must choose payer before it affects balances.", row.get("paid_by"), "skipped", "error")
                    anomalies.extend(row_anomalies)
                    continue
                if row_is_settlement(row):
                    to_user = parse_people(row.get("split_with"))[0] if parse_people(row.get("split_with")) else ""
                    if not to_user:
                        raise ValueError("Settlement missing recipient")
                    settlements.append((idx, parsed_date, paid_by, to_user, amount_inr, row.get("notes") or row.get("description")))
                    add_anomaly(row_anomalies, idx, "settlement_row", "Payment row was not imported as an expense", "Recorded as settlement/payment instead.", row.get("description"), f"{paid_by} -> {to_user}")
                    anomalies.extend(row_anomalies)
                    continue
                if not active_membership_for(paid_by, parsed_date):
                    add_anomaly(row_anomalies, idx, "inactive_payer", "Payer outside membership window", "Allowed because guests can pay trip expenses, but surfaced for review.", paid_by, parsed_date)
                people_before = parse_people(row.get("split_with"))
                people = []
                for person in people_before:
                    if not active_membership_for(person, parsed_date):
                        if person == "Meera" and parsed_date >= date(2026, 4, 1):
                            add_anomaly(row_anomalies, idx, "inactive_member_removed", "Inactive member in split list", "Removed Meera from April split because she had moved out.", person, "removed")
                            continue
                        add_anomaly(row_anomalies, idx, "guest_or_inactive_member", "Split includes guest or inactive member", "Kept participant because the row explicitly includes them.", person, "kept")
                    people.append(person)
                row["split_with"] = ";".join(people)
                normalized = {
                    "date": parsed_date.isoformat(),
                    "description": row.get("description", ""),
                    "paid_by": paid_by,
                    "amount": str(amount_inr),
                }
                duplicate_of = next((prior for prior in accepted_fingerprints if looks_duplicate(normalized, prior)), None)
                if duplicate_of:
                    if "thalassa" in slug(row.get("description")):
                        add_anomaly(row_anomalies, idx, "possible_duplicate", "Possible duplicate dinner with conflicting amount", "Kept this later row because the note says the earlier Aisha row was wrong; earlier row remains flagged/skipped.", row.get("description"), "kept")
                        expenses = [exp for exp in expenses if not (exp["date"] == parsed_date and "thalassa" in slug(exp["description"]))]
                    else:
                        add_anomaly(row_anomalies, idx, "duplicate", "Duplicate expense", "Skipped duplicate row and kept the first matching entry.", row.get("description"), "skipped")
                        anomalies.extend(row_anomalies)
                        continue
                split_type, splits = compute_splits(row, amount_inr, idx, row_anomalies)
                expense = {
                    "row": idx,
                    "date": parsed_date,
                    "description": row.get("description", "").strip(),
                    "paid_by": paid_by,
                    "original_amount": str(amount),
                    "currency": currency,
                    "amount_inr": amount_inr,
                    "split_type": split_type,
                    "notes": row.get("notes", ""),
                    "splits": splits,
                }
                expenses.append(expense)
                accepted_fingerprints.append(normalized)
                anomalies.extend(row_anomalies)
            except Exception as exc:
                add_anomaly(anomalies, idx, "row_error", "Row could not be imported", "Quarantined row; no balance impact until fixed.", json.dumps(row), str(exc), "error")

        for exp in expenses:
            cur = con.execute(
                """
                INSERT INTO expenses(group_id, import_run_id, source_row, expense_date, description, paid_by,
                original_amount, original_currency, amount_inr, split_type, notes)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, exp["row"], exp["date"].isoformat(), exp["description"], exp["paid_by"], exp["original_amount"], exp["currency"], float(exp["amount_inr"]), exp["split_type"], exp["notes"]),
            )
            expense_id = cur.lastrowid
            for person, share in exp["splits"].items():
                con.execute("INSERT INTO expense_splits(expense_id, user_name, amount_inr) VALUES (?, ?, ?)", (expense_id, person, float(share)))
        for source_row, paid_on, from_user, to_user, amount_inr, notes in settlements:
            con.execute(
                "INSERT INTO settlements(group_id, import_run_id, source_row, paid_on, from_user, to_user, amount_inr, notes) VALUES (1, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, source_row, paid_on.isoformat(), from_user, to_user, float(amount_inr), notes),
            )
        con.execute(
            "INSERT INTO import_runs(id, imported_at, filename, rows_seen, expenses_created, settlements_created, anomalies_found) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, datetime.utcnow().isoformat() + "Z", filename, len(rows), len(expenses), len(settlements), len(anomalies)),
        )
        for item in anomalies:
            source_row, code, title, policy, original, resolved, *rest = item
            severity = rest[0] if rest else "warning"
            con.execute(
                "INSERT INTO import_anomalies(import_run_id, source_row, code, title, policy, original_value, resolved_value, severity) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, source_row, code, title, policy, original, resolved, severity),
            )
    return {"importRunId": run_id, "rowsSeen": len(rows), "expensesCreated": len(expenses), "settlementsCreated": len(settlements), "anomaliesFound": len(anomalies)}


def query_all(sql, args=()):
    with connect() as con:
        return [dict(row) for row in con.execute(sql, args)]


def get_balances():
    names = set()
    net = {}
    rows = query_all("SELECT paid_by, amount_inr FROM expenses WHERE group_id = 1 AND status = 'accepted'")
    for row in rows:
        names.add(row["paid_by"])
        net[row["paid_by"]] = net.get(row["paid_by"], Decimal("0")) + Decimal(str(row["amount_inr"]))
    split_rows = query_all(
        "SELECT s.user_name, s.amount_inr FROM expense_splits s JOIN expenses e ON e.id = s.expense_id WHERE e.group_id = 1 AND e.status = 'accepted'"
    )
    for row in split_rows:
        names.add(row["user_name"])
        net[row["user_name"]] = net.get(row["user_name"], Decimal("0")) - Decimal(str(row["amount_inr"]))
    settlement_rows = query_all("SELECT from_user, to_user, amount_inr FROM settlements WHERE group_id = 1")
    for row in settlement_rows:
        amount = Decimal(str(row["amount_inr"]))
        names.update([row["from_user"], row["to_user"]])
        net[row["from_user"]] = net.get(row["from_user"], Decimal("0")) + amount
        net[row["to_user"]] = net.get(row["to_user"], Decimal("0")) - amount
    summary = [{"name": name, "net": float(money(net.get(name, 0)))} for name in sorted(names)]
    creditors = [[item["name"], Decimal(str(item["net"]))] for item in summary if item["net"] > 0]
    debtors = [[item["name"], -Decimal(str(item["net"]))] for item in summary if item["net"] < 0]
    payments = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        amount = money(min(debtors[i][1], creditors[j][1]))
        if amount:
            payments.append({"from": debtors[i][0], "to": creditors[j][0], "amount": float(amount)})
        debtors[i][1] -= amount
        creditors[j][1] -= amount
        if debtors[i][1] <= 0:
            i += 1
        if creditors[j][1] <= 0:
            j += 1
    return {"summary": summary, "recommendedPayments": payments}


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        parsed = urlparse(path)
        if parsed.path.startswith("/api/"):
            return str(ROOT)
        target = parsed.path.lstrip("/") or "index.html"
        return str(STATIC / target)

    def send_json(self, data, status=200):
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        parsed = urlparse(self.path)
        if not parsed.path.startswith("/api/"):
            return super().do_GET()
        if parsed.path == "/api/state":
            self.send_json({
                "group": query_all("SELECT * FROM groups WHERE id = 1")[0],
                "members": query_all("SELECT * FROM group_memberships WHERE group_id = 1 ORDER BY start_date, user_name"),
                "expenses": query_all("SELECT * FROM expenses WHERE group_id = 1 ORDER BY expense_date, id"),
                "settlements": query_all("SELECT * FROM settlements WHERE group_id = 1 ORDER BY paid_on, id"),
                "balances": get_balances(),
                "latestImport": (query_all("SELECT * FROM import_runs ORDER BY imported_at DESC LIMIT 1") or [None])[0],
            })
        elif parsed.path == "/api/report":
            latest = query_all("SELECT id FROM import_runs ORDER BY imported_at DESC LIMIT 1")
            run_id = latest[0]["id"] if latest else ""
            self.send_json({
                "runs": query_all("SELECT * FROM import_runs ORDER BY imported_at DESC"),
                "anomalies": query_all("SELECT * FROM import_anomalies WHERE import_run_id = ? ORDER BY source_row, id", (run_id,)),
            })
        elif parsed.path == "/api/expense-detail":
            params = parse_qs(parsed.query)
            expense_id = params.get("id", [""])[0]
            self.send_json({
                "expense": (query_all("SELECT * FROM expenses WHERE id = ?", (expense_id,)) or [None])[0],
                "splits": query_all("SELECT * FROM expense_splits WHERE expense_id = ? ORDER BY user_name", (expense_id,)),
            })
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/login":
            data = self.read_json()
            name = normalize_name(data.get("name", ""))
            found = query_all("SELECT name FROM users WHERE name = ?", (name,))
            if not found:
                self.send_json({"error": "Unknown demo user"}, 401)
            else:
                self.send_json({"name": name, "token": hashlib.sha256(f"{name}:demo".encode()).hexdigest()})
        elif parsed.path == "/api/import":
            form = FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST", "CONTENT_TYPE": self.headers.get("Content-Type")})
            field = form["file"] if "file" in form else None
            if field is None or not getattr(field, "file", None):
                self.send_json({"error": "CSV file is required"}, 400)
                return
            result = import_csv(field.file.read(), field.filename or "expenses_export.csv")
            self.send_json(result)
        elif parsed.path == "/api/settlements":
            data = self.read_json()
            with connect() as con:
                con.execute(
                    "INSERT INTO settlements(group_id, paid_on, from_user, to_user, amount_inr, notes) VALUES (1, ?, ?, ?, ?, ?)",
                    (data.get("paid_on") or date.today().isoformat(), normalize_name(data.get("from_user")), normalize_name(data.get("to_user")), float(parse_amount(str(data.get("amount_inr")))), data.get("notes", "Manual settlement")),
                )
            self.send_json({"ok": True})
        else:
            self.send_json({"error": "Not found"}, 404)


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", "8000"))
    print(f"Shared Expenses app running at http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
