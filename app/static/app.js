const state = {
  token: null,
  email: null,
  sessionId: null,
  currentTurnTrace: [],
};

const TOOL_LABELS = {
  search_restaurants: "Searching restaurants",
  get_menu: "Retrieving restaurant menu",
  add_to_cart: "Adding dish to cart",
  update_cart_item: "Updating cart quantity",
  view_cart: "Retrieving cart",
  preview_order: "Preparing order preview",
  place_order: "Placing order",
  track_order: "Tracking order",
  cancel_order: "Cancelling order",
};

const el = (id) => document.getElementById(id);

function showError(targetId, message) {
  const box = el(targetId);
  if (!message) {
    box.textContent = "";
    box.classList.add("hidden");
    return;
  }
  box.textContent = message;
  box.classList.remove("hidden");
}

function setSignedIn(token, email) {
  state.token = token;
  state.email = email;
  el("auth-status").textContent = `Signed in as ${email}`;
  el("chat-input").disabled = false;
  el("send-btn").disabled = false;
  el("save-profile-btn").disabled = false;
  el("refresh-cart-btn").disabled = false;
  refreshCart();
  restoreLatestSession();
}

async function apiFetch(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }
  const resp = await fetch(path, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(data.detail || `Request failed (${resp.status})`);
  }
  return data;
}

async function handleAuth(endpoint) {
  showError("auth-error", "");
  const email = el("email-input").value.trim();
  const password = el("password-input").value;
  try {
    const data = await apiFetch(endpoint, {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setSignedIn(data.access_token, data.email);
  } catch (err) {
    showError("auth-error", err.message);
  }
}

async function saveProfile() {
  showError("auth-error", "");
  const allergensRaw = el("allergens-input").value.trim();
  const allergens = allergensRaw
    ? allergensRaw.split(",").map((s) => s.trim()).filter(Boolean)
    : [];
  const budgetVal = el("budget-input").value.trim();

  try {
    await apiFetch("/api/profile", {
      method: "POST",
      body: JSON.stringify({
        diet: el("diet-select").value,
        city: el("city-input").value.trim(),
        allergens,
        default_budget: budgetVal ? Number(budgetVal) : null,
      }),
    });
    appendMessage("assistant", "Profile updated. Genie will respect your updated preferences.");
  } catch (err) {
    showError("auth-error", err.message);
  }
}

function appendMessage(role, text) {
  const container = el("chat-messages");
  const div = document.createElement("div");
  div.className = `message ${role}`;

  const roleEl = document.createElement("div");
  roleEl.className = "msg-role";
  roleEl.textContent = role === "user" ? "You" : "Genie";

  const bodyEl = document.createElement("div");
  bodyEl.className = "msg-body";
  bodyEl.textContent = text;

  div.appendChild(roleEl);
  div.appendChild(bodyEl);
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function renderCart(cart) {
  const box = el("cart-content");
  if (!cart || !cart.items || cart.items.length === 0) {
    box.className = "cart-content empty-state";
    box.textContent = "Your cart is empty.";
    return;
  }

  box.className = "cart-content";
  box.innerHTML = "";

  const restEl = document.createElement("div");
  restEl.style.fontWeight = "700";
  restEl.style.marginBottom = "8px";
  restEl.textContent = cart.restaurant_name || cart.restaurant_id;
  box.appendChild(restEl);

  cart.items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "cart-item";
    row.textContent = `${item.dish_name} × ${item.quantity} (₹${item.unit_price}) = ₹${item.line_total}`;
    box.appendChild(row);
  });

  const totalEl = document.createElement("div");
  totalEl.className = "cart-total";
  totalEl.textContent = `Subtotal: ₹${cart.subtotal} | Total: ₹${cart.total}`;
  box.appendChild(totalEl);
}

function renderOrderPreview(preview, requiresConfirmation, requiresHighValue) {
  const card = el("preview-card");
  const content = el("preview-content");
  const btn = el("confirm-order-btn");

  if (!preview && !requiresConfirmation) {
    card.classList.add("hidden");
    return;
  }

  card.classList.remove("hidden");
  if (preview) {
    content.innerHTML = "";
    const lines = [
      `Restaurant: ${preview.restaurant_name}`,
      ...preview.items.map((i) => `${i.dish_name} × ${i.quantity} — ₹${i.line_total}`),
      `Subtotal: ₹${preview.subtotal}`,
      `Delivery Fee: ₹${preview.delivery_fee}`,
      `Total: ₹${preview.total_amount}`,
      `Address: ${preview.delivery_address}`,
      `Estimated Delivery: ${preview.estimated_minutes} mins`,
    ];
    lines.forEach((line) => {
      const p = document.createElement("div");
      p.textContent = line;
      content.appendChild(p);
    });
  }

  btn.textContent = requiresHighValue
    ? "Confirm High-Value Order (> ₹2,000)"
    : "Confirm & Place Order";
}

function formatStatusDisplay(rawStatus) {
  if (rawStatus === "running") return { text: "Running", cls: "running" };
  if (rawStatus === "success") return { text: "Success", cls: "success" };
  return { text: "Failed", cls: "failed" };
}

function formatTraceArgs(args) {
  if (!args || typeof args !== "object") return "";
  const entries = Object.entries(args).filter(
    ([k, v]) => v !== null && v !== undefined && v !== "" && !["token", "password", "api_key", "secret"].includes(k.toLowerCase())
  );
  if (entries.length === 0) return "args: (none)";
  return "args: " + entries.map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ");
}

function renderToolTrace(trace) {
  state.currentTurnTrace = Array.isArray(trace) ? [...trace] : [];
  const box = el("tool-trace");
  if (!state.currentTurnTrace || state.currentTurnTrace.length === 0) {
    box.className = "tool-trace empty-state";
    box.textContent = "No tool calls in this turn.";
    return;
  }

  box.className = "tool-trace";
  box.innerHTML = "";
  state.currentTurnTrace.forEach((entry, idx) => {
    const row = document.createElement("div");
    row.className = "trace-item";

    const header = document.createElement("div");
    header.className = "trace-header";

    const title = document.createElement("span");
    const label = entry.label || TOOL_LABELS[entry.tool] || entry.tool;
    title.textContent = `${idx + 1}. ${label}`;
    header.appendChild(title);

    const statusInfo = formatStatusDisplay(entry.status);
    const badge = document.createElement("span");
    badge.className = `badge ${statusInfo.cls}`;
    badge.textContent = statusInfo.text;
    header.appendChild(badge);
    row.appendChild(header);

    const toolCode = document.createElement("div");
    toolCode.className = "trace-tool-name";
    toolCode.textContent = entry.tool;
    row.appendChild(toolCode);

    const argsEl = document.createElement("div");
    argsEl.className = "trace-args";
    argsEl.textContent = formatTraceArgs(entry.args);
    row.appendChild(argsEl);

    const summaryText = entry.error || entry.summary || entry.warning;
    if (summaryText) {
      const note = document.createElement("div");
      note.className = `trace-summary ${statusInfo.cls === "failed" ? "failed" : ""}`;
      note.textContent = summaryText;
      row.appendChild(note);
    }

    if (entry.warning && entry.warning !== summaryText) {
      const warn = document.createElement("div");
      warn.className = "trace-summary";
      warn.textContent = entry.warning;
      row.appendChild(warn);
    }

    box.appendChild(row);
  });
}

function upsertTraceEntry(entry) {
  if (!entry) return;
  const list = [...state.currentTurnTrace];
  const existingIdx = entry.id ? list.findIndex((t) => t.id === entry.id) : -1;
  if (existingIdx >= 0) {
    list[existingIdx] = entry;
  } else {
    list.push(entry);
  }
  renderToolTrace(list);
}

async function refreshCart() {
  if (!state.token) return;
  try {
    const cart = await apiFetch("/api/cart");
    renderCart(cart);
  } catch (err) {
    showError("chat-error", err.message);
  }
}

async function restoreLatestSession() {
  if (!state.token) return;
  try {
    const data = await apiFetch("/api/genie/sessions");
    const sessions = data.sessions || [];
    const latest = sessions.find((s) => s.message_count > 0);
    if (!latest) return;

    const history = await apiFetch(`/api/genie/sessions/${latest.session_id}`);
    state.sessionId = history.session_id;

    const box = el("chat-messages");
    box.innerHTML = "";
    let lastTrace = [];
    (history.messages || []).forEach((msg) => {
      appendMessage(msg.role, msg.content);
      if (msg.role === "assistant" && Array.isArray(msg.tool_trace)) {
        lastTrace = msg.tool_trace;
      }
    });
    renderToolTrace(lastTrace);

    if (history.pending_confirmation_id) {
      renderOrderPreview(
        null,
        true,
        Number(history.pending_total || 0) > 2000 && Number(history.confirmation_stage || 0) === 0
      );
    }
  } catch (err) {
    showError("chat-error", err.message);
  }
}

async function sendChatMessage(messageText) {
  showError("chat-error", "");
  appendMessage("user", messageText);
  // Clear previous turn's trace before starting the new turn
  renderToolTrace([]);
  el("loading-indicator").classList.remove("hidden");
  el("send-btn").disabled = true;

  try {
    const headers = { "Content-Type": "application/json" };
    if (state.token) {
      headers["Authorization"] = `Bearer ${state.token}`;
    }
    const resp = await fetch("/api/genie/chat/stream", {
      method: "POST",
      headers,
      body: JSON.stringify({
        message: messageText,
        session_id: state.sessionId,
      }),
    });
    if (!resp.ok || !resp.body) {
      const errData = await resp.json().catch(() => ({}));
      throw new Error(errData.detail || `Request failed (${resp.status})`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalData = null;

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (!line.trim()) continue;
        const evt = JSON.parse(line);
        if (evt.type === "trace") {
          upsertTraceEntry(evt.entry);
        } else if (evt.type === "done") {
          finalData = evt.data;
        } else if (evt.type === "error") {
          throw new Error(evt.detail || "Genie request failed");
        }
      }
    }

    if (finalData) {
      state.sessionId = finalData.session_id;
      appendMessage("assistant", finalData.reply);
      renderToolTrace(finalData.tool_trace);
      renderCart(finalData.cart);
      renderOrderPreview(
        finalData.order_preview,
        finalData.requires_confirmation,
        finalData.requires_high_value_confirmation
      );
    }
  } catch (err) {
    showError("chat-error", err.message);
  } finally {
    el("loading-indicator").classList.add("hidden");
    el("send-btn").disabled = false;
  }
}

async function confirmPreviewedOrder() {
  if (!state.sessionId) return;
  showError("chat-error", "");
  renderToolTrace([]);
  el("loading-indicator").classList.remove("hidden");
  el("confirm-order-btn").disabled = true;

  try {
    const data = await apiFetch(`/api/genie/sessions/${state.sessionId}/confirm`, {
      method: "POST",
    });
    appendMessage("assistant", data.reply);
    renderToolTrace(data.tool_trace);
    renderCart(data.cart);
    renderOrderPreview(
      data.order_preview,
      data.requires_confirmation,
      data.requires_high_value_confirmation
    );
  } catch (err) {
    showError("chat-error", err.message);
  } finally {
    el("loading-indicator").classList.add("hidden");
    el("confirm-order-btn").disabled = false;
  }
}

el("login-btn").addEventListener("click", () => handleAuth("/api/auth/login"));
el("signup-btn").addEventListener("click", () => handleAuth("/api/auth/signup"));
el("save-profile-btn").addEventListener("click", saveProfile);
el("refresh-cart-btn").addEventListener("click", refreshCart);
el("confirm-order-btn").addEventListener("click", confirmPreviewedOrder);

el("new-chat-btn").addEventListener("click", () => {
  state.sessionId = null;
  el("chat-messages").innerHTML = "";
  appendMessage("assistant", "Started a new conversation. How can I help you order?");
  renderOrderPreview(null, false, false);
  renderToolTrace([]);
});

el("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = el("chat-input").value.trim();
  if (!text) return;
  el("chat-input").value = "";
  sendChatMessage(text);
});
