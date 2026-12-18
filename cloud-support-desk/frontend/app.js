const API = "/api";
const rows = document.querySelector("#ticket-rows");
const search = document.querySelector("#search");
const statusFilter = document.querySelector("#status-filter");
const dialog = document.querySelector("#ticket-dialog");
const form = document.querySelector("#ticket-form");
let tickets = [];
let toastTimer;

document.querySelector("#current-date").textContent = new Intl.DateTimeFormat("en", {
  weekday: "long", month: "long", day: "numeric", year: "numeric",
}).format(new Date()).toUpperCase();

async function api(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}

function showToast(message) {
  const toast = document.querySelector("#toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2800);
}

function dateLabel(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(new Date(value));
}

function safe(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

function renderTickets() {
  const query = search.value.trim().toLowerCase();
  const wantedStatus = statusFilter.value;
  const visible = tickets.filter((ticket) => {
    const matchesText = `${ticket.title} ${ticket.description} ${ticket.category}`.toLowerCase().includes(query);
    return matchesText && (wantedStatus === "All" || ticket.status === wantedStatus);
  });
  document.querySelector("#nav-count").textContent = tickets.filter((ticket) => ticket.status === "Open").length;
  document.querySelector("#result-count").textContent = `${visible.length} ${visible.length === 1 ? "ticket" : "tickets"}`;
  if (!visible.length) {
    rows.innerHTML = `<tr><td colspan="6" class="empty">${tickets.length ? "No tickets match those filters." : "No tickets yet. Create one to get started."}</td></tr>`;
    return;
  }
  rows.innerHTML = visible.map((ticket) => {
    const priorityClass = `priority-${ticket.priority.toLowerCase()}`;
    const statusClass = `status-${ticket.status.toLowerCase().replaceAll(" ", "-")}`;
    return `<tr>
      <td class="ticket-title">${safe(ticket.title)}<small>#${ticket.id} · ${safe(ticket.description || "No description provided")}</small></td>
      <td class="category">${safe(ticket.category)}</td>
      <td><span class="badge ${priorityClass}">${safe(ticket.priority)}</span></td>
      <td><span class="badge ${statusClass}">${safe(ticket.status)}</span></td>
      <td class="date">${dateLabel(ticket.created_at)}</td>
      <td class="row-actions"><label class="sr-only" for="status-${ticket.id}">Update status for ticket ${ticket.id}</label><select id="status-${ticket.id}" data-ticket-id="${ticket.id}" aria-label="Update ticket status"><option ${ticket.status === "Open" ? "selected" : ""}>Open</option><option ${ticket.status === "In Progress" ? "selected" : ""}>In Progress</option><option ${ticket.status === "Resolved" ? "selected" : ""}>Resolved</option></select></td>
    </tr>`;
  }).join("");
}

async function loadDashboard() {
  try {
    const [ticketData, stats] = await Promise.all([api("/tickets"), api("/stats")]);
    tickets = ticketData;
    document.querySelector("#stat-total").textContent = stats.total;
    document.querySelector("#stat-open").textContent = stats.open;
    document.querySelector("#stat-progress").textContent = stats.in_progress;
    document.querySelector("#stat-resolved").textContent = stats.resolved;
    renderTickets();
    await loadHealth();
  } catch (error) {
    rows.innerHTML = `<tr><td colspan="6" class="empty">Could not load data: ${safe(error.message)}. Check the API and database logs.</td></tr>`;
    document.querySelector("#result-count").textContent = "Connection error";
    setHealth(false, "Could not load dashboard data. Check whether the services are running.");
  }
}

async function loadHealth() {
  const status = document.querySelector("#health-status");
  try {
    const readiness = await api("/ready");
    setHealth(true, `API is responding and PostgreSQL is ${readiness.database}.`);
    status.innerHTML = "<i></i> Operational";
  } catch {
    setHealth(false, "The API cannot reach PostgreSQL. Check the backend and database logs.");
  }
}

function setHealth(healthy, message) {
  const status = document.querySelector("#health-status");
  document.querySelector("#health-message").textContent = message;
  status.classList.toggle("down", !healthy);
  if (!healthy) status.innerHTML = "<i></i> Attention";
  else status.innerHTML = "<i></i> Operational";
}

document.querySelector("#new-ticket").addEventListener("click", () => {
  form.reset();
  document.querySelector("#form-error").textContent = "";
  dialog.showModal();
});
document.querySelector("#close-dialog").addEventListener("click", () => dialog.close());
document.querySelector("#cancel-dialog").addEventListener("click", () => dialog.close());
document.querySelector("#refresh-tickets").addEventListener("click", loadDashboard);
document.querySelector("#refresh-health").addEventListener("click", loadHealth);
search.addEventListener("input", renderTickets);
statusFilter.addEventListener("change", renderTickets);
rows.addEventListener("change", async (event) => {
  const select = event.target.closest("select[data-ticket-id]");
  if (!select) return;
  try {
    await api(`/tickets/${select.dataset.ticketId}`, { method: "PATCH", body: JSON.stringify({ status: select.value }) });
    showToast("Ticket status updated.");
    await loadDashboard();
  } catch (error) { showToast(error.message); }
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(form);
  const payload = Object.fromEntries(formData.entries());
  try {
    await api("/tickets", { method: "POST", body: JSON.stringify(payload) });
    dialog.close();
    showToast("Ticket created and saved to PostgreSQL.");
    await loadDashboard();
  } catch (error) { document.querySelector("#form-error").textContent = error.message; }
});

loadDashboard();
