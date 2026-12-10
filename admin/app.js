const state = {
  apiBase: localStorage.getItem("qd_admin_api_base") || window.location.origin,
  token: localStorage.getItem("qd_admin_token") || "",
  adminEmail: localStorage.getItem("qd_admin_email") || "",
  section: "overview",
  pages: { users: 1, daily: 1, redeemed: 1, licenses: 1, requests: 1, audit: 1 },
};

const qs = (id) => document.getElementById(id);

function showToast(msg) {
  const el = qs("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 3200);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtDate(val) {
  if (!val) return "-";
  try {
    return new Date(val).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" });
  } catch {
    return String(val);
  }
}

function statusBadge(status) {
  const s = String(status || "").toLowerCase();
  if (["published", "approved", "active", "fulfilled", "sent", "success"].includes(s)) {
    return `<span class="badge badge-green">${escapeHtml(status)}</span>`;
  }
  if (["rejected", "revoked", "failed", "blocked"].includes(s)) {
    return `<span class="badge badge-red">${escapeHtml(status)}</span>`;
  }
  if (["pending", "pending_review", "generating", "partial", "dry_run"].includes(s)) {
    return `<span class="badge badge-amber">${escapeHtml(status)}</span>`;
  }
  return `<span class="badge badge-blue">${escapeHtml(status)}</span>`;
}

async function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  const resp = await fetch(`${state.apiBase}${path}`, { ...options, headers });
  if (resp.status === 401 || resp.status === 403) {
    if (!path.includes("/auth/admin/login")) {
      logout();
    }
  }
  const isJson = (resp.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await resp.json() : await resp.text();
  if (!resp.ok) {
    throw new Error(data?.detail || data || `Request failed (${resp.status})`);
  }
  return data;
}

function updateIstClock() {
  try {
    const now = new Date().toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      dateStyle: "medium",
      timeStyle: "short",
    });
    qs("ist-clock").textContent = `IST: ${now}`;
  } catch {}
}

function openModal(title, bodyHtml, footerHtml = "", { wide = false } = {}) {
  qs("modal-title").textContent = title;
  qs("modal-body").innerHTML = bodyHtml;
  qs("modal-footer").innerHTML = footerHtml;
  document.querySelector(".modal-card")?.classList.toggle("modal-wide", Boolean(wide));
  qs("modal-backdrop").classList.remove("hidden");
}

function closeModal() {
  qs("modal-backdrop").classList.add("hidden");
}

function renderPagination(elId, page, pageSize, total, onPage) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const el = qs(elId);
  el.innerHTML = `
    <span class="muted">Page ${page} of ${totalPages} (${total} total)</span>
    <button class="btn btn-outline btn-sm" ${page <= 1 ? "disabled" : ""} id="${elId}-prev">Prev</button>
    <button class="btn btn-outline btn-sm" ${page >= totalPages ? "disabled" : ""} id="${elId}-next">Next</button>
  `;
  qs(`${elId}-prev`)?.addEventListener("click", () => onPage(page - 1));
  qs(`${elId}-next`)?.addEventListener("click", () => onPage(page + 1));
}

// --- Auth ---
function showApp() {
  qs("login-screen").classList.add("hidden");
  qs("dashboard-shell").classList.remove("hidden");
  qs("admin-identity").textContent = state.adminEmail || "Admin";
  loadSection(state.section);
}

function logout() {
  state.token = "";
  localStorage.removeItem("qd_admin_token");
  qs("dashboard-shell").classList.add("hidden");
  qs("login-screen").classList.remove("hidden");
}

// --- Section Loaders ---
async function loadOverview() {
  const d = await apiFetch("/api/analytics/overview");
  const cards = [
    ["Total Registered Users", d.total_registered_users, `Active: ${d.active_users}`],
    ["Daily Active Users (IST)", d.daily_active_users, `Date: ${d.today_ist}`],
    ["Free Users", d.free_users, "Balance = 0"],
    ["Users With Credits", d.users_with_redeemed_credits, "Permanent credit holders"],
    ["Total Redeemed Credits", d.total_redeemed_credits, "Never expire"],
    ["Total Quotations Generated", d.total_quotations_generated, "Daily + Redeemed"],
    ["Daily Generation Status", d.daily_quotation_status, d.daily_batch_model || "Not generated yet"],
    ["Total Licenses", d.total_licenses, "Issued codes"],
    ["Pending License Requests", d.pending_license_requests, "Awaiting review"],
  ];
  qs("overview-cards").innerHTML = cards
    .map(
      ([label, val, sub]) => `
      <div class="kpi-card">
        <div class="kpi-label">${escapeHtml(label)}</div>
        <div class="kpi-value">${escapeHtml(val)}</div>
        <div class="kpi-sub">${escapeHtml(sub)}</div>
      </div>`
    )
    .join("");
}

async function loadUsers() {
  const search = encodeURIComponent(qs("users-search").value.trim());
  const d = await apiFetch(`/api/admin/users?search=${search}&page=${state.pages.users}&page_size=15`);
  qs("users-tbody").innerHTML = d.items
    .map(
      (u) => `
      <tr>
        <td><strong>${escapeHtml(u.email)}</strong><br><span class="muted">${escapeHtml(u.full_name || "-")}</span></td>
        <td>${u.is_blocked ? statusBadge("blocked") : statusBadge("active")}</td>
        <td>${u.daily_used} / ${u.daily_limit}</td>
        <td><strong>${u.redeemed_balance}</strong> <span class="muted">(granted ${u.total_granted})</span></td>
        <td>${fmtDate(u.created_at)}</td>
        <td>
          <div class="btn-row">
            <button class="btn btn-outline btn-sm" onclick="viewUserDetail('${u.id}')">Details</button>
            <button class="btn btn-outline btn-sm" onclick="openCreditModal('${u.id}', '${escapeHtml(u.email)}')">Credits</button>
            <button class="btn ${u.is_blocked ? "btn-success" : "btn-danger"} btn-sm" onclick="toggleBlockUser('${u.id}', ${!u.is_blocked})">
              ${u.is_blocked ? "Unblock" : "Block"}
            </button>
          </div>
        </td>
      </tr>`
    )
    .join("");
  renderPagination("users-pagination", d.page, d.page_size, d.total, (p) => {
    state.pages.users = p;
    loadUsers();
  });
}

window.viewUserDetail = async (userId) => {
  const d = await apiFetch(`/api/admin/users/${userId}`);
  const quotesHtml = d.redeemed_quotations.length
    ? d.redeemed_quotations
        .map((q) => `<div class="quote-row"><div>"${escapeHtml(q.quotation_text)}" — <strong>${escapeHtml(q.author)}</strong></div><span class="badge badge-blue">${escapeHtml(q.category)}</span></div>`)
        .join("")
    : `<p class="muted">No redeemed quotations generated yet.</p>`;
  const txHtml = d.credit_transactions.length
    ? d.credit_transactions
        .map((t) => `<div class="quote-row"><div><strong>${escapeHtml(t.transaction_type)}</strong> (${t.delta > 0 ? "+" : ""}${t.delta}) — ${escapeHtml(t.description)}</div><span>Bal: ${t.balance_after}</span></div>`)
        .join("")
    : `<p class="muted">No credit transactions yet.</p>`;

  openModal(
    `User: ${d.user.email}`,
    `<div class="stack">
      <div><strong>Full Name:</strong> ${escapeHtml(d.user.full_name || "-")} | <strong>Created:</strong> ${fmtDate(d.user.created_at)}</div>
      <div><strong>Daily Usage (${d.daily_usage.usage_date}):</strong> ${d.daily_usage.free_used_count} / ${d.daily_usage.free_limit}</div>
      <div><strong>Redeemed Balance:</strong> ${d.redeemed_balance.balance} (Granted: ${d.redeemed_balance.total_granted}, Consumed: ${d.redeemed_balance.total_consumed})</div>
      <h4>Recent Redeemed Quotations</h4>
      ${quotesHtml}
      <h4>Credit Ledger</h4>
      ${txHtml}
    </div>`
  );
};

window.openCreditModal = (userId, email) => {
  openModal(
    `Adjust Credits — ${email}`,
    `<form id="credit-adj-form" class="stack">
      <label class="field"><span>Credit Delta (positive to grant, negative to revoke)</span><input id="adj-delta" type="number" required placeholder="e.g. 50 or -10" /></label>
      <label class="field"><span>Audit Reason (required)</span><input id="adj-reason" required minlength="3" placeholder="e.g. Support compensation" /></label>
      <button type="submit" class="btn btn-primary">Apply Audited Adjustment</button>
    </form>`
  );
  qs("credit-adj-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch(`/api/admin/users/${userId}/credits`, {
        method: "POST",
        body: JSON.stringify({
          delta: parseInt(qs("adj-delta").value, 10),
          reason: qs("adj-reason").value.trim(),
        }),
      });
      closeModal();
      showToast("Credits adjusted and logged.");
      loadUsers();
    } catch (err) {
      alert(err.message);
    }
  };
};

window.toggleBlockUser = async (userId, shouldBlock) => {
  const reason = shouldBlock ? prompt("Reason for blocking user:", "Policy violation") ?? "" : "";
  if (shouldBlock && reason === null) return;
  await apiFetch(`/api/admin/users/${userId}/block`, {
    method: "PATCH",
    body: JSON.stringify({ is_blocked: shouldBlock, reason }),
  });
  showToast(shouldBlock ? "User blocked." : "User unblocked.");
  loadUsers();
};

async function loadDailyBatches() {
  const d = await apiFetch(`/api/admin/daily-batches?page=${state.pages.daily}&page_size=5`);
  const container = qs("daily-batches-container");
  if (!d.items.length) {
    container.innerHTML = `<p class="muted">No daily batches generated yet. A batch is created once the first user requests today's quotes.</p>`;
  } else {
    container.innerHTML = d.items
      .map(
        (b) => `
      <div class="batch-card">
        <div class="batch-head">
          <div>
            <strong>${escapeHtml(b.batch_date)}</strong> ${statusBadge(b.status)}
            <span class="muted">Model: ${escapeHtml(b.gemini_model || "-")} | Created: ${fmtDate(b.created_at)}</span>
          </div>
          <div class="btn-row">
            ${b.status !== "published" ? `<button class="btn btn-success btn-sm" onclick="publishBatch('${b.id}')">Approve &amp; Publish</button>` : ""}
          </div>
        </div>
        ${b.error_message ? `<div class="alert alert-danger">${escapeHtml(b.error_message)}</div>` : ""}
        ${b.quotations
          .map(
            (q, i) => `
          <div class="quote-row">
            <div style="flex:1; min-width:240px;">
              <strong>#${q.position_in_batch || i + 1}</strong> "${escapeHtml(q.quotation_text)}"
              <div class="muted">— ${escapeHtml(q.author)} · ${escapeHtml(q.category)} (${escapeHtml(q.language)}) ${statusBadge(q.approval_status)}</div>
            </div>
            <div class="btn-row">
              <button class="btn btn-outline btn-sm" onclick='editQuoteModal(${JSON.stringify(q)})'>Edit</button>
              <button class="btn btn-success btn-sm" onclick="setQuoteStatus('${q.id}', 'approved')">Approve</button>
              <button class="btn btn-danger btn-sm" onclick="setQuoteStatus('${q.id}', 'rejected')">Reject</button>
            </div>
          </div>`
          )
          .join("")}
      </div>`
      )
      .join("");
  }
  renderPagination("daily-batches-pagination", d.page, d.page_size, d.total, (p) => {
    state.pages.daily = p;
    loadDailyBatches();
  });
}

window.publishBatch = async (batchId) => {
  await apiFetch(`/api/admin/daily-batches/${batchId}/publish`, { method: "POST" });
  showToast("Batch published.");
  loadDailyBatches();
};

window.setQuoteStatus = async (quoteId, approvalStatus) => {
  await apiFetch(`/api/admin/quotations/${quoteId}`, {
    method: "PATCH",
    body: JSON.stringify({ approval_status: approvalStatus }),
  });
  showToast(`Quotation ${approvalStatus}.`);
  loadDailyBatches();
};

window.editQuoteModal = (q) => {
  openModal(
    "Edit Quotation",
    `<form id="edit-quote-form" class="stack">
      <label class="field"><span>Quotation Text</span><textarea id="eq-text" rows="3" required>${escapeHtml(q.quotation_text)}</textarea></label>
      <div class="form-row">
        <label class="field"><span>Author</span><input id="eq-author" value="${escapeHtml(q.author)}" required /></label>
        <label class="field"><span>Category</span><input id="eq-category" value="${escapeHtml(q.category)}" required /></label>
      </div>
      <label class="field"><span>Approval Status</span>
        <select id="eq-status">
          <option value="approved" ${q.approval_status === "approved" ? "selected" : ""}>Approved</option>
          <option value="pending" ${q.approval_status === "pending" ? "selected" : ""}>Pending</option>
          <option value="rejected" ${q.approval_status === "rejected" ? "selected" : ""}>Rejected</option>
        </select>
      </label>
      <button type="submit" class="btn btn-primary">Save Quotation</button>
    </form>`
  );
  qs("edit-quote-form").onsubmit = async (e) => {
    e.preventDefault();
    await apiFetch(`/api/admin/quotations/${q.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        quotation_text: qs("eq-text").value,
        author: qs("eq-author").value,
        category: qs("eq-category").value,
        approval_status: qs("eq-status").value,
      }),
    });
    closeModal();
    showToast("Quotation updated.");
    loadDailyBatches();
  };
};

async function loadRedeemedQuotations() {
  const email = encodeURIComponent(qs("redeemed-email-search").value.trim());
  const [d, logs] = await Promise.all([
    apiFetch(`/api/admin/redeemed-quotations?email=${email}&page=${state.pages.redeemed}&page_size=15`),
    apiFetch(`/api/admin/generation-logs?page=1&page_size=20`),
  ]);
  qs("redeemed-tbody").innerHTML = d.items
    .map(
      (r) => `
      <tr>
        <td>${escapeHtml(r.user_email)}</td>
        <td>"${escapeHtml(r.quotation_text)}"</td>
        <td>${escapeHtml(r.author)}<br><span class="badge badge-blue">${escapeHtml(r.category)}</span></td>
        <td>${r.transaction_delta ?? "-1"} (bal: ${r.balance_after ?? "-"})</td>
        <td>${fmtDate(r.created_at)}</td>
      </tr>`
    )
    .join("");
  renderPagination("redeemed-pagination", d.page, d.page_size, d.total, (p) => {
    state.pages.redeemed = p;
    loadRedeemedQuotations();
  });

  qs("gen-logs-tbody").innerHTML = logs.items
    .map(
      (l) => `
      <tr>
        <td>${escapeHtml(l.generator_type)}</td>
        <td>${escapeHtml(l.gemini_model)}</td>
        <td>${statusBadge(l.status)}</td>
        <td>${l.attempt_number}</td>
        <td>${l.latency_ms ?? "-"} ms</td>
        <td class="muted">${escapeHtml(l.error_message || "-")}</td>
        <td>${fmtDate(l.created_at)}</td>
      </tr>`
    )
    .join("");
}

async function loadLicenses() {
  const statusFilter = encodeURIComponent(qs("license-status-filter").value);
  const search = encodeURIComponent(qs("license-search").value.trim());
  const [plans, lics] = await Promise.all([
    apiFetch("/api/admin/license-plans"),
    apiFetch(`/api/admin/licenses?status_filter=${statusFilter}&search=${search}&page=${state.pages.licenses}&page_size=20`),
  ]);

  qs("plans-list").innerHTML = plans
    .map((p) => `<span class="chip">${escapeHtml(p.name)} (${p.credits_amount} quotes · Never expires)</span>`)
    .join("");

  qs("licenses-tbody").innerHTML = lics.items
    .map(
      (l) => `
      <tr>
        <td><code>${escapeHtml(l.code_masked)}</code></td>
        <td>${l.code ? `<code>${escapeHtml(l.code)}</code>` : `<span class="muted">Redacted</span>`}</td>
        <td><strong>${l.credits_amount}</strong></td>
        <td>${statusBadge(l.status)}</td>
        <td>${escapeHtml(l.redeemed_by_email || "-")}</td>
        <td><span class="badge badge-blue">Never</span></td>
        <td>
          <div class="btn-row">
            ${l.status === "active" ? `<button class="btn btn-outline btn-sm" onclick="openSendLicenseEmailModal('${l.id}', '${escapeHtml(l.code_masked)}', ${l.credits_amount})">Email</button>` : ""}
            ${l.status === "active" ? `<button class="btn btn-danger btn-sm" onclick="revokeLicense('${l.id}')">Revoke</button>` : "-"}
          </div>
        </td>
      </tr>`
    )
    .join("");
  renderPagination("licenses-pagination", lics.page, lics.page_size, lics.total, (p) => {
    state.pages.licenses = p;
    loadLicenses();
  });
}

window.openSendLicenseEmailModal = (licenseId, codeMasked, creditsAmount) => {
  openModal(
    `Email License ${codeMasked} (${creditsAmount} Credits)`,
    `<form id="send-lic-email-form" class="stack">
      <label class="field"><span>Recipient Email</span><input id="sle-email" type="email" required placeholder="user@example.com" /></label>
      <label class="field"><span>Recipient Name</span><input id="sle-name" placeholder="Optional customer name" /></label>
      <label class="field"><span>Admin Note (optional)</span><textarea id="sle-notes" rows="2" placeholder="Included inside the styled HTML email..."></textarea></label>
      <button type="submit" class="btn btn-primary">Send Beautiful HTML Email via Brevo</button>
    </form>`
  );
  qs("send-lic-email-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch(`/api/admin/licenses/${licenseId}/send-email`, {
        method: "POST",
        body: JSON.stringify({
          email: qs("sle-email").value.trim(),
          full_name: qs("sle-name").value.trim(),
          admin_notes: qs("sle-notes").value.trim(),
        }),
      });
      showToast(`Email sent via Brevo to ${res.recipient_email}`);
      openModal(
        "Email Delivered via Brevo",
        `<div class="stack">
          <div class="alert alert-success">Sent <strong>${escapeHtml(res.subject)}</strong> to <strong>${escapeHtml(res.recipient_email)}</strong> (Message ID: <code>${escapeHtml(res.message_id)}</code>)</div>
          <iframe id="email-preview-iframe" class="email-preview-frame" sandbox=""></iframe>
        </div>`,
        `<button class="btn btn-outline" onclick="closeModal()">Close</button>`,
        { wide: true }
      );
      qs("email-preview-iframe").srcdoc = res.html_preview || "";
    } catch (err) {
      showToast(`Brevo error: ${err.message}`);
    }
  };
};

window.revokeLicense = async (licenseId) => {
  if (!confirm("Revoke this unused license code?")) return;
  await apiFetch(`/api/admin/licenses/${licenseId}/revoke`, { method: "POST" });
  showToast("License revoked.");
  loadLicenses();
};

function renderEmailDeliveryCell(r) {
  const st = String(r.email_status || "not_sent").toLowerCase();
  if (st === "sent") {
    return `${statusBadge("sent")}<div class="muted" style="font-size:0.76rem;margin-top:4px;">${fmtDate(r.email_sent_at)}</div>`;
  }
  if (st === "failed") {
    const errText = r.email_error ? String(r.email_error) : "Delivery failed";
    return `${statusBadge("failed")}<div class="muted" style="font-size:0.76rem;margin-top:4px;max-width:180px;" title="${escapeHtml(errText)}">${escapeHtml(errText.slice(0, 55))}${errText.length > 55 ? "..." : ""}</div>`;
  }
  return `<span class="muted">Not sent</span>`;
}

async function loadRedeemRequests() {
  const statusFilter = encodeURIComponent(qs("req-status-filter").value);
  const search = encodeURIComponent(qs("req-search").value.trim());
  const [d, brevoStatus] = await Promise.all([
    apiFetch(`/api/admin/redeem-requests?status_filter=${statusFilter}&search=${search}&page=${state.pages.requests}&page_size=20`),
    apiFetch("/api/admin/email/status"),
  ]);

  const banner = qs("brevo-requests-banner");
  banner.classList.remove("hidden", "brevo-banner-warn");
  if (brevoStatus.configured) {
    banner.innerHTML = `
      <div><strong>Brevo Email Connected</strong> &mdash; Sending styled HTML license emails as <code>${escapeHtml(brevoStatus.sender_name)} &lt;${escapeHtml(brevoStatus.sender_email)}&gt;</code> (${escapeHtml(brevoStatus.source)}).</div>
      <button class="btn btn-outline btn-sm" onclick="loadSection('notifications')">Brevo Settings</button>
    `;
  } else {
    banner.classList.add("brevo-banner-warn");
    banner.innerHTML = `
      <div><strong>Brevo Email Not Configured</strong> &mdash; Add your Brevo API key and verified sender email to automatically deliver license codes.</div>
      <button class="btn btn-primary btn-sm" onclick="loadSection('notifications')">Configure Brevo</button>
    `;
  }

  qs("requests-tbody").innerHTML = d.items
    .map(
      (r) => `
      <tr>
        <td><code>${escapeHtml(r.id.slice(0, 8))}</code></td>
        <td><strong>${escapeHtml(r.full_name)}</strong><br><span class="muted">${escapeHtml(r.email)}</span></td>
        <td><strong>${r.requested_quantity}</strong></td>
        <td>${fmtDate(r.created_at)}</td>
        <td>${statusBadge(r.status)}</td>
        <td>${r.generated_license_code ? `<code>${escapeHtml(r.generated_license_code)}</code>` : escapeHtml(r.generated_license_masked || "-")}</td>
        <td>${renderEmailDeliveryCell(r)}</td>
        <td>
          <div class="btn-row">
            ${r.status === "pending" ? `<button class="btn btn-outline btn-sm" onclick="actRequest('${r.id}', 'approve')">Approve</button>` : ""}
            ${!r.generated_license_id && r.status !== "rejected" ? `<button class="btn btn-primary btn-sm" onclick="actRequest('${r.id}', 'generate_license', true)">Generate &amp; Email</button>` : ""}
            ${r.generated_license_id ? `<button class="btn btn-primary btn-sm" onclick="actRequest('${r.id}', 'send_email')">${r.email_status === "sent" ? "Resend Email" : "Send Email"}</button>` : ""}
            <button class="btn btn-outline btn-sm" onclick="previewRequestEmail('${r.id}')">Preview HTML</button>
            ${r.status !== "fulfilled" && r.status !== "rejected" ? `<button class="btn btn-success btn-sm" onclick="actRequest('${r.id}', 'fulfill')">Mark Fulfilled</button>` : ""}
            ${r.status === "pending" ? `<button class="btn btn-danger btn-sm" onclick="actRequest('${r.id}', 'reject')">Reject</button>` : ""}
          </div>
        </td>
      </tr>`
    )
    .join("");
  renderPagination("requests-pagination", d.page, d.page_size, d.total, (p) => {
    state.pages.requests = p;
    loadRedeemRequests();
  });
}

window.previewRequestEmail = async (reqId) => {
  try {
    const p = await apiFetch(`/api/admin/redeem-requests/${reqId}/email-preview`);
    openModal(
      `HTML Email Preview — ${p.recipient_email}`,
      `<div class="stack">
        <div class="muted"><strong>Subject:</strong> ${escapeHtml(p.subject)}</div>
        ${p.is_placeholder_code ? `<div class="alert alert-danger">Preview uses a placeholder code until you click <strong>Generate &amp; Email</strong>.</div>` : ""}
        <iframe id="email-preview-iframe" class="email-preview-frame" sandbox=""></iframe>
      </div>`,
      `${!p.is_placeholder_code ? `<button class="btn btn-primary" onclick="actRequest('${reqId}', 'send_email')">Send via Brevo Now</button>` : `<button class="btn btn-primary" onclick="actRequest('${reqId}', 'generate_license', true)">Generate &amp; Email Now</button>`}
       <button class="btn btn-outline" onclick="closeModal()">Close</button>`,
      { wide: true }
    );
    qs("email-preview-iframe").srcdoc = p.html_content || "";
  } catch (err) {
    showToast(`Preview failed: ${err.message}`);
  }
};

window.actRequest = async (reqId, action, sendEmail = false) => {
  try {
    const d = await apiFetch(`/api/admin/redeem-requests/${reqId}/action`, {
      method: "POST",
      body: JSON.stringify({ action, send_email: sendEmail }),
    });
    if (d.email_status === "sent" && (action === "generate_license" || action === "send_email")) {
      showToast(`License emailed via Brevo to ${d.email}!`);
    } else if (d.email_status === "failed" && action === "generate_license" && sendEmail) {
      showToast("License generated, but Brevo email failed.");
    } else {
      showToast(`Request updated: ${d.status}`);
    }

    if (d.generated_license_code || d.email_html_preview) {
      let bannerHtml = "";
      if (d.email_status === "sent") {
        bannerHtml = `<div class="alert alert-success">Styled HTML email delivered via Brevo to <strong>${escapeHtml(d.email)}</strong> (Message ID: <code>${escapeHtml(d.email_message_id || "sent")}</code>).</div>`;
      } else if (d.email_status === "failed") {
        bannerHtml = `<div class="alert alert-danger">License generated safely, but Brevo email failed: <strong>${escapeHtml(d.email_error || "Unknown error")}</strong>. Configure Brevo in Notifications &amp; Settings and click <strong>Send Email</strong>.</div>`;
      } else {
        bannerHtml = `<p>Permanent license code for <strong>${escapeHtml(d.email)}</strong> (${escapeHtml(d.full_name)}, ${d.requested_quantity} credits):</p>`;
      }

      const previewSection = d.email_html_preview
        ? `<div><div class="muted" style="margin-bottom:6px;"><strong>Email HTML Delivered:</strong> ${escapeHtml(d.email_subject || "")}</div><iframe id="email-preview-iframe" class="email-preview-frame" sandbox=""></iframe></div>`
        : "";

      openModal(
        d.email_status === "sent" ? "License Generated & Emailed via Brevo" : "License Details & Brevo Delivery",
        `<div class="stack">
          ${bannerHtml}
          ${d.generated_license_code ? `<div class="code-box">${escapeHtml(d.generated_license_code)}</div>` : ""}
          ${previewSection}
        </div>`,
        `${d.generated_license_code ? `<button id="copy-gen-code-btn" class="btn btn-outline">Copy Code</button>` : ""}
         ${d.email_status === "failed" ? `<button class="btn btn-primary" onclick="closeModal(); loadSection('notifications')">Configure Brevo</button>` : ""}
         <button class="btn btn-primary" onclick="closeModal()">Done</button>`,
        { wide: Boolean(d.email_html_preview) }
      );
      if (d.email_html_preview && qs("email-preview-iframe")) {
        qs("email-preview-iframe").srcdoc = d.email_html_preview;
      }
      qs("copy-gen-code-btn")?.addEventListener("click", () => {
        navigator.clipboard?.writeText(d.generated_license_code || "");
        showToast("Code copied!");
      });
    }
    loadRedeemRequests();
  } catch (err) {
    showToast(`Action failed: ${err.message}`);
    loadRedeemRequests();
  }
};

async function loadNotificationsAndSettings() {
  const [settings, history, brevoStatus] = await Promise.all([
    apiFetch("/api/settings"),
    apiFetch("/api/admin/notifications/history"),
    apiFetch("/api/admin/email/status"),
  ]);
  qs("set-notif-time").value = settings.daily_notification_time_ist?.value || "08:00";
  qs("set-notif-enabled").checked = settings.daily_notifications_enabled?.value !== "false";
  qs("set-require-approval").checked = settings.require_admin_approval_before_publish?.value === "true";
  qs("set-daily-quota").value = settings.daily_free_quota?.value || "5";

  const badge = qs("brevo-status-badge");
  badge.className = "badge";
  if (brevoStatus.configured) {
    badge.classList.add("badge-green");
    badge.textContent = `Configured (${brevoStatus.source})`;
  } else {
    badge.classList.add("badge-amber");
    badge.textContent = "Not Configured";
  }
  qs("brevo-api-key").value = "";
  qs("brevo-api-key").placeholder = brevoStatus.api_key_masked
    ? `Saved: ${brevoStatus.api_key_masked} (leave blank to keep)`
    : "xkeysib-...";
  qs("brevo-sender-email").value = brevoStatus.sender_email || "";
  qs("brevo-sender-name").value = brevoStatus.sender_name || "QuoteDaily";

  qs("notif-history-tbody").innerHTML = history
    .map(
      (n) => `
      <tr>
        <td>${escapeHtml(n.notification_type)}</td>
        <td><strong>${escapeHtml(n.title)}</strong></td>
        <td>${escapeHtml(n.body)}</td>
        <td>${statusBadge(n.delivery_status)}</td>
        <td>${n.success_count} / ${n.recipients_count}</td>
        <td>${fmtDate(n.created_at)}</td>
      </tr>`
    )
    .join("");
}

async function loadAuditLogs() {
  const d = await apiFetch(`/api/admin/audit-logs?page=${state.pages.audit}&page_size=25`);
  qs("audit-tbody").innerHTML = d.items
    .map(
      (a) => `
      <tr>
        <td>${escapeHtml(a.admin_email)}</td>
        <td><strong>${escapeHtml(a.action)}</strong></td>
        <td>${escapeHtml(a.target_type)} ${a.target_id ? `<code>${escapeHtml(a.target_id.slice(0, 8))}</code>` : ""}</td>
        <td><code>${escapeHtml(a.details_json)}</code></td>
        <td>${fmtDate(a.created_at)}</td>
      </tr>`
    )
    .join("");
  renderPagination("audit-pagination", d.page, d.page_size, d.total, (p) => {
    state.pages.audit = p;
    loadAuditLogs();
  });
}

const SECTION_TITLES = {
  overview: "Dashboard Overview",
  users: "User Management",
  "daily-quotes": "Daily Quotation Management",
  "redeemed-quotes": "Redeemed Quotations & Logs",
  licenses: "Licenses & Plans",
  "redeem-requests": "Redeem Requests",
  notifications: "Notifications & Settings",
  "audit-logs": "Administrator Audit Logs",
};

async function loadSection(name) {
  state.section = name;
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.section === name));
  document.querySelectorAll(".section").forEach((s) => s.classList.toggle("active", s.id === `section-${name}`));
  qs("page-title").textContent = SECTION_TITLES[name] || "QuoteDaily Admin";
  qs("sidebar").classList.remove("open");

  try {
    if (name === "overview") await loadOverview();
    else if (name === "users") await loadUsers();
    else if (name === "daily-quotes") await loadDailyBatches();
    else if (name === "redeemed-quotes") await loadRedeemedQuotations();
    else if (name === "licenses") await loadLicenses();
    else if (name === "redeem-requests") await loadRedeemRequests();
    else if (name === "notifications") await loadNotificationsAndSettings();
    else if (name === "audit-logs") await loadAuditLogs();
  } catch (err) {
    showToast(`Error: ${err.message}`);
  }
}

// --- Event Wiring ---
document.addEventListener("DOMContentLoaded", () => {
  qs("login-api-base").value = state.apiBase;
  updateIstClock();
  setInterval(updateIstClock, 30000);

  qs("admin-login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    qs("login-error").classList.add("hidden");
    state.apiBase = qs("login-api-base").value.replace(/\/+$/, "");
    localStorage.setItem("qd_admin_api_base", state.apiBase);
    try {
      const res = await apiFetch("/api/auth/admin/login", {
        method: "POST",
        body: JSON.stringify({
          email: qs("login-email").value.trim(),
          password: qs("login-password").value,
        }),
      });
      state.token = res.access_token;
      state.adminEmail = res.email;
      localStorage.setItem("qd_admin_token", res.access_token);
      localStorage.setItem("qd_admin_email", res.email);
      showApp();
    } catch (err) {
      qs("login-error").textContent = err.message;
      qs("login-error").classList.remove("hidden");
    }
  });

  document.querySelectorAll(".nav-item").forEach((btn) =>
    btn.addEventListener("click", () => loadSection(btn.dataset.section))
  );

  qs("logout-btn").addEventListener("click", logout);
  qs("refresh-btn").addEventListener("click", () => loadSection(state.section));
  qs("open-sidebar-btn").addEventListener("click", () => qs("sidebar").classList.add("open"));
  qs("close-sidebar-btn").addEventListener("click", () => qs("sidebar").classList.remove("open"));
  qs("modal-close-btn").addEventListener("click", closeModal);

  qs("users-search-btn").addEventListener("click", () => { state.pages.users = 1; loadUsers(); });
  qs("redeemed-search-btn").addEventListener("click", () => { state.pages.redeemed = 1; loadRedeemedQuotations(); });
  qs("license-filter-btn").addEventListener("click", () => { state.pages.licenses = 1; loadLicenses(); });
  qs("req-filter-btn").addEventListener("click", () => { state.pages.requests = 1; loadRedeemRequests(); });

  qs("open-manual-quote-btn").addEventListener("click", () => {
    openModal(
      "Create Manual Daily Quotation",
      `<form id="manual-quote-form" class="stack">
        <label class="field"><span>Quotation Text</span><textarea id="mq-text" rows="3" required></textarea></label>
        <div class="form-row">
          <label class="field"><span>Author</span><input id="mq-author" required /></label>
          <label class="field"><span>Category</span><input id="mq-category" value="Inspiration" required /></label>
        </div>
        <button type="submit" class="btn btn-primary">Add to Today's Batch</button>
      </form>`
    );
    qs("manual-quote-form").onsubmit = async (e) => {
      e.preventDefault();
      await apiFetch("/api/admin/daily-quotations/manual", {
        method: "POST",
        body: JSON.stringify({
          quotation_text: qs("mq-text").value,
          author: qs("mq-author").value,
          category: qs("mq-category").value,
        }),
      });
      closeModal();
      showToast("Manual quotation added.");
      loadDailyBatches();
    };
  });

  qs("regenerate-today-btn").addEventListener("click", async () => {
    if (!confirm("Explicitly regenerate today's 5 daily quotations using Gemini? Existing quotes for today will be replaced.")) return;
    try {
      await apiFetch("/api/admin/daily-batches/regenerate", {
        method: "POST",
        body: JSON.stringify({ confirm: true }),
      });
      showToast("Today's batch regenerated.");
      loadDailyBatches();
    } catch (err) {
      showToast(`Regeneration failed: ${err.message}`);
    }
  });

  qs("create-plan-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/admin/license-plans", {
        method: "POST",
        body: JSON.stringify({
          name: qs("plan-name").value,
          credits_amount: parseInt(qs("plan-credits").value, 10),
          description: qs("plan-desc").value,
        }),
      });
      e.target.reset();
      showToast("License plan created.");
      loadLicenses();
    } catch (err) {
      showToast(err.message);
    }
  });

  qs("generate-licenses-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/admin/licenses/generate", {
        method: "POST",
        body: JSON.stringify({
          credits_amount: parseInt(qs("gen-credits").value, 10),
          count: parseInt(qs("gen-count").value, 10),
          prefix: qs("gen-prefix").value,
          notes: qs("gen-notes").value,
        }),
      });
      const box = qs("newly-generated-box");
      box.innerHTML = `<strong>Generated ${res.count} permanent license(s):</strong><br><code>${res.licenses.map((l) => escapeHtml(l.code)).join(", ")}</code>`;
      box.classList.remove("hidden");
      showToast(`Generated ${res.count} license(s).`);
      loadLicenses();
    } catch (err) {
      showToast(err.message);
    }
  });

  qs("export-licenses-csv-btn").addEventListener("click", async () => {
    const statusFilter = encodeURIComponent(qs("license-status-filter").value);
    const resp = await fetch(`${state.apiBase}/api/admin/licenses/export/csv?status_filter=${statusFilter}`, {
      headers: { Authorization: `Bearer ${state.token}` },
    });
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "quotedaily_licenses.csv";
    a.click();
    URL.revokeObjectURL(url);
  });

  qs("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await apiFetch("/api/settings", {
      method: "PUT",
      body: JSON.stringify({
        daily_notification_time_ist: qs("set-notif-time").value,
        daily_notifications_enabled: qs("set-notif-enabled").checked,
        require_admin_approval_before_publish: qs("set-require-approval").checked,
        daily_free_quota: parseInt(qs("set-daily-quota").value, 10),
      }),
    });
    showToast("Settings saved.");
  });

  qs("brevo-settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const payload = {
        brevo_sender_email: qs("brevo-sender-email").value.trim(),
        brevo_sender_name: qs("brevo-sender-name").value.trim() || "QuoteDaily",
      };
      const rawKey = qs("brevo-api-key").value.trim();
      if (rawKey) {
        payload.brevo_api_key = rawKey;
      }
      await apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast("Brevo configuration saved.");
      loadNotificationsAndSettings();
    } catch (err) {
      showToast(`Failed to save Brevo settings: ${err.message}`);
    }
  });

  qs("brevo-test-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/admin/email/test", {
        method: "POST",
        body: JSON.stringify({
          recipient_email: qs("brevo-test-email").value.trim(),
          recipient_name: "QuoteDaily Admin",
        }),
      });
      showToast(`Test email sent via Brevo to ${res.recipient_email}`);
      openModal(
        "Brevo Test Email Delivered",
        `<div class="stack">
          <div class="alert alert-success">Sent <strong>${escapeHtml(res.subject)}</strong> to <strong>${escapeHtml(res.recipient_email)}</strong> (Message ID: <code>${escapeHtml(res.message_id)}</code>).</div>
          <iframe id="email-preview-iframe" class="email-preview-frame" sandbox=""></iframe>
        </div>`,
        `<button class="btn btn-primary" onclick="closeModal()">Close</button>`,
        { wide: true }
      );
      qs("email-preview-iframe").srcdoc = res.html_preview || "";
    } catch (err) {
      showToast(`Test email failed: ${err.message}`);
    }
  });

  qs("send-notif-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await apiFetch("/api/admin/notifications/send", {
      method: "POST",
      body: JSON.stringify({
        notification_type: qs("notif-type").value,
        title: qs("notif-title").value,
        body: qs("notif-body").value,
      }),
    });
    e.target.reset();
    showToast(`Notification logged (${res.delivery_status}).`);
    loadNotificationsAndSettings();
  });

  if (state.token) {
    showApp();
  }
});
