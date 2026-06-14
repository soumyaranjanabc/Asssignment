const state = {
  user: JSON.parse(localStorage.getItem("expenseUser") || "null"),
  tab: "overview",
  data: null,
  report: null,
  selectedExpense: null,
};

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

function fmt(value) {
  return rupees.format(Number(value || 0));
}

async function api(path, options = {}) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function load() {
  state.data = await api("/api/state");
  state.report = await api("/api/report");
  render();
}

function mount(html) {
  document.getElementById("app").innerHTML = html;
}

function loginView() {
  mount(`
    <section class="login">
      <div class="login-panel">
        <div class="login-copy">
          <h1>Shared expenses, finally explainable.</h1>
          <p>Import the messy flatmate spreadsheet, review every anomaly, and see exactly who owes whom.</p>
        </div>
        <form class="login-form" id="loginForm">
          <h2>Demo login</h2>
          <p class="muted">Use Aisha, Rohan, Priya, Meera, Dev, or Sam. Password is <strong>demo</strong>.</p>
          <input name="name" type="text" placeholder="Aisha" required>
          <input name="password" type="text" placeholder="demo" required>
          <button class="primary-button">Log in</button>
          <p id="loginError" class="bad"></p>
        </form>
      </div>
    </section>
  `);
  document.getElementById("loginForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const user = await api("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: form.get("name"), password: form.get("password") }),
      });
      state.user = user;
      localStorage.setItem("expenseUser", JSON.stringify(user));
      await load();
    } catch (error) {
      document.getElementById("loginError").textContent = error.message;
    }
  });
}

function layout(inner) {
  const tabs = [
    ["overview", "Overview"],
    ["import", "Import report"],
    ["expenses", "Expenses"],
    ["members", "Members"],
    ["settlements", "Settlements"],
  ];
  mount(`
    <div class="shell">
      <aside class="sidebar">
        <div class="brand">
          <h1>${state.data.group.name}</h1>
          <p>Relational SQLite app with explicit import policies.</p>
        </div>
        <nav class="nav">
          ${tabs.map(([id, label]) => `<button data-tab="${id}" class="${state.tab === id ? "active" : ""}">${label}</button>`).join("")}
        </nav>
        <p class="user-note">Signed in as ${state.user.name}</p>
        <button class="secondary-button" id="logout">Log out</button>
      </aside>
      <section class="content">${inner}</section>
    </div>
  `);
  document.querySelectorAll("[data-tab]").forEach((button) => button.addEventListener("click", () => {
    state.tab = button.dataset.tab;
    render();
  }));
  document.getElementById("logout").addEventListener("click", () => {
    localStorage.removeItem("expenseUser");
    state.user = null;
    loginView();
  });
}

function overview() {
  const balances = state.data.balances.summary;
  const payments = state.data.balances.recommendedPayments;
  const latest = state.data.latestImport;
  return `
    <div class="topbar">
      <div>
        <h2>Balance dashboard</h2>
        <p>One-number summary, recommended settlements, and traceable expense detail.</p>
      </div>
      <button class="primary-button" id="refresh">Refresh</button>
    </div>
    <div class="grid three">
      <div class="card"><h3>Expenses</h3><div class="metric">${state.data.expenses.length}</div><p class="muted">Accepted rows affecting balances</p></div>
      <div class="card"><h3>Anomalies</h3><div class="metric warn">${latest ? latest.anomalies_found : 0}</div><p class="muted">Surfaced during latest import</p></div>
      <div class="card"><h3>Settlements</h3><div class="metric">${state.data.settlements.length}</div><p class="muted">Payments already recorded</p></div>
    </div>
    <div class="grid two" style="margin-top:16px">
      <div class="card">
        <h3>Individual balance summary</h3>
        <div class="split-list">
          ${balances.map((b) => `<div class="split-row"><strong>${b.name}</strong><span class="${b.net >= 0 ? "good" : "bad"}">${b.net >= 0 ? "gets" : "owes"} ${fmt(Math.abs(b.net))}</span></div>`).join("") || "<p class='muted'>Import the CSV to calculate balances.</p>"}
        </div>
      </div>
      <div class="card">
        <h3>Who pays whom</h3>
        <div class="split-list">
          ${payments.map((p) => `<div class="split-row"><strong>${p.from} pays ${p.to}</strong><span>${fmt(p.amount)}</span></div>`).join("") || "<p class='muted'>No open debts after current settlements.</p>"}
        </div>
      </div>
    </div>
  `;
}

function importReport() {
  const latest = state.data.latestImport;
  const anomalies = state.report.anomalies;
  return `
    <div class="topbar">
      <div>
        <h2>CSV import</h2>
        <p>Upload the assignment file exactly as provided. The importer detects, reports, and applies documented policies.</p>
      </div>
    </div>
    <div class="card">
      <form id="importForm" class="upload">
        <input type="file" name="file" accept=".csv" required>
        <button class="primary-button">Import CSV</button>
        <span id="importStatus" class="muted">${latest ? `${latest.filename}: ${latest.rows_seen} rows, ${latest.anomalies_found} anomalies` : "No import yet"}</span>
      </form>
    </div>
    <div class="card" style="margin-top:16px">
      <h3>Import report</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Row</th><th>Severity</th><th>Problem</th><th>Policy / action taken</th><th>Original</th><th>Resolved</th></tr></thead>
          <tbody>
            ${anomalies.map((a) => `<tr><td>${a.source_row || ""}</td><td><span class="pill ${a.severity}">${a.severity}</span></td><td>${a.title}</td><td>${a.policy}</td><td>${a.original_value || ""}</td><td>${a.resolved_value || ""}</td></tr>`).join("") || "<tr><td colspan='6'>Import the CSV to generate a report.</td></tr>"}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function expenses() {
  const detail = state.selectedExpense;
  return `
    <div class="topbar">
      <div>
        <h2>Expenses</h2>
        <p>Click an expense to see the exact split that contributes to each person’s balance.</p>
      </div>
    </div>
    <div class="grid ${detail ? "two" : ""}">
      <div class="card table-wrap">
        <table>
          <thead><tr><th>Date</th><th>Description</th><th>Paid by</th><th>Amount</th><th>Split</th></tr></thead>
          <tbody>
            ${state.data.expenses.map((e) => `<tr class="expense-row" data-id="${e.id}"><td>${e.expense_date}</td><td><strong>${e.description}</strong><br><span class="muted">CSV row ${e.source_row || "manual"}</span></td><td>${e.paid_by}</td><td>${fmt(e.amount_inr)}</td><td>${e.split_type}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
      ${detail ? `<div class="card"><h3>${detail.expense.description}</h3><p class="muted">${detail.expense.paid_by} paid ${fmt(detail.expense.amount_inr)} on ${detail.expense.expense_date}</p><div class="split-list">${detail.splits.map((s) => `<div class="split-row"><strong>${s.user_name}</strong><span>${fmt(s.amount_inr)}</span></div>`).join("")}</div></div>` : ""}
    </div>
  `;
}

function members() {
  return `
    <div class="topbar"><div><h2>Members</h2><p>Membership windows make Sam’s March exclusion and Meera’s April removal explicit.</p></div></div>
    <div class="card table-wrap">
      <table>
        <thead><tr><th>Name</th><th>Role</th><th>Joined</th><th>Left</th></tr></thead>
        <tbody>${state.data.members.map((m) => `<tr><td>${m.user_name}</td><td>${m.role}</td><td>${m.start_date}</td><td>${m.end_date || "Active"}</td></tr>`).join("")}</tbody>
      </table>
    </div>
  `;
}

function settlements() {
  const people = state.data.members.map((m) => m.user_name);
  return `
    <div class="topbar"><div><h2>Settlements</h2><p>Record a payment without pretending it was an expense.</p></div></div>
    <div class="card">
      <form id="settlementForm" class="settlement-form">
        <select name="from_user">${people.map((p) => `<option>${p}</option>`).join("")}</select>
        <select name="to_user">${people.map((p) => `<option>${p}</option>`).join("")}</select>
        <input name="amount_inr" type="number" min="0.01" step="0.01" placeholder="Amount" required>
        <input name="paid_on" type="date" value="${new Date().toISOString().slice(0,10)}">
        <button class="primary-button">Record</button>
      </form>
    </div>
    <div class="card table-wrap" style="margin-top:16px">
      <table>
        <thead><tr><th>Date</th><th>From</th><th>To</th><th>Amount</th><th>Notes</th></tr></thead>
        <tbody>${state.data.settlements.map((s) => `<tr><td>${s.paid_on}</td><td>${s.from_user}</td><td>${s.to_user}</td><td>${fmt(s.amount_inr)}</td><td>${s.notes || ""}</td></tr>`).join("")}</tbody>
      </table>
    </div>
  `;
}

function render() {
  if (!state.user) return loginView();
  if (!state.data) return mount("<p>Loading...</p>");
  const views = { overview, import: importReport, expenses, members, settlements };
  layout(views[state.tab]());
  const refresh = document.getElementById("refresh");
  if (refresh) refresh.addEventListener("click", load);
  const importForm = document.getElementById("importForm");
  if (importForm) importForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const status = document.getElementById("importStatus");
    status.textContent = "Importing and validating...";
    try {
      const result = await api("/api/import", { method: "POST", body: new FormData(importForm) });
      status.textContent = `${result.expensesCreated} expenses, ${result.settlementsCreated} settlements, ${result.anomaliesFound} anomalies`;
      await load();
    } catch (error) {
      status.textContent = error.message;
    }
  });
  const settlementForm = document.getElementById("settlementForm");
  if (settlementForm) settlementForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(settlementForm);
    await api("/api/settlements", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(form.entries())),
    });
    await load();
  });
  document.querySelectorAll(".expense-row").forEach((row) => row.addEventListener("click", async () => {
    state.selectedExpense = await api(`/api/expense-detail?id=${row.dataset.id}`);
    render();
  }));
}

render();
if (state.user) load();
