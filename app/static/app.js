const state = {
  token: null,
  email: null,
  sessionId: null,
  currentTurnTrace: [],
  selectedAllergens: [],
  knownOrderIds: [],
  ordersById: {},
  isSending: false,
  isConfirming: false,
  voiceRecognition: null,
  voiceListening: false,
  voiceTranscriptFinal: "",
  voiceMuted: false,
  lastInputWasVoice: false,
  lastAssistantReply: "",
};

const COMMON_CITIES = [
  "Hyderabad",
  "Bengaluru",
  "Chennai",
  "Mumbai",
  "Delhi",
  "Pune",
  "Vijayawada",
  "Visakhapatnam",
  "Kolkata",
];

const COMMON_ALLERGENS = [
  { label: "Peanuts", value: "peanut" },
  { label: "Tree nuts", value: "tree_nut" },
  { label: "Milk / Dairy", value: "dairy" },
  { label: "Eggs", value: "egg" },
  { label: "Soy", value: "soy" },
  { label: "Wheat / Gluten", value: "gluten" },
  { label: "Fish", value: "fish" },
  { label: "Shellfish", value: "shellfish" },
  { label: "Sesame", value: "sesame" },
];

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

function showView(viewName) {
  el("landing-view").classList.toggle("hidden", viewName !== "landing");
  el("auth-view").classList.toggle("hidden", viewName !== "auth");
  el("dashboard-view").classList.toggle("hidden", viewName !== "dashboard");
}

function setAuthMode(mode) {
  const isSignup = mode === "signup";
  el("auth-tab-login").classList.toggle("active", !isSignup);
  el("auth-tab-signup").classList.toggle("active", isSignup);
  el("auth-tab-login").setAttribute("aria-selected", !isSignup ? "true" : "false");
  el("auth-tab-signup").setAttribute("aria-selected", isSignup ? "true" : "false");
  el("login-btn").classList.toggle("hidden", isSignup);
  el("signup-btn").classList.toggle("hidden", !isSignup);
  el("auth-heading").textContent = isSignup ? "Create Your Twiggy Genie Account" : "Welcome Back to Twiggy Genie";
  el("auth-subheading").textContent = isSignup
    ? "Set up your account to save dietary preferences and order safely."
    : "Sign in to access your saved preferences, cart, and Genie assistant.";
  el("auth-switch-prompt").textContent = isSignup ? "Already have an account?" : "New to Twiggy Genie?";
  el("auth-switch-link").textContent = isSignup ? "Log in instead" : "Create an account";
  el("password-input").setAttribute("autocomplete", isSignup ? "new-password" : "current-password");
  showError("auth-error", "");
}

function setSignedIn(token, email) {
  state.token = token;
  state.email = email;
  el("auth-status").textContent = `Signed in as ${email}`;
  el("chat-input").disabled = false;
  el("send-btn").disabled = false;
  el("save-profile-btn").disabled = false;
  el("refresh-cart-btn").disabled = false;
  el("clear-cart-btn").disabled = false;
  el("voice-mic-btn").disabled = false;
  el("voice-mode-btn").disabled = false;
  el("voice-mute-btn").disabled = false;
  el("refresh-orders-btn").disabled = false;
  el("clear-history-btn").disabled = false;
  showView("dashboard");
  switchSidebarTab("trace");
  loadProfile();
  refreshCart();
  refreshOrderHistory();
  restoreLatestSession();
}

function normalizeAllergenTerm(raw) {
  return (raw || "").trim().toLowerCase().replace(/\s+/g, "_");
}

function renderAllergenChips() {
  const box = el("allergen-chips");
  box.innerHTML = "";
  state.selectedAllergens.forEach((allergen) => {
    const chip = document.createElement("span");
    chip.className = "chip";
    const match = COMMON_ALLERGENS.find((a) => a.value === allergen);
    chip.textContent = match ? match.label : allergen;

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.setAttribute("aria-label", `Remove ${allergen}`);
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", () => {
      state.selectedAllergens = state.selectedAllergens.filter((a) => a !== allergen);
      renderAllergenChips();
      renderAllergenDropdown(el("allergen-input").value);
    });

    chip.appendChild(removeBtn);
    box.appendChild(chip);
  });
}

function addAllergen(rawValue) {
  const normalized = normalizeAllergenTerm(rawValue);
  if (!normalized) return;
  if (!state.selectedAllergens.includes(normalized)) {
    state.selectedAllergens.push(normalized);
  }
  el("allergen-input").value = "";
  renderAllergenChips();
  renderAllergenDropdown("");
}

function renderCityDropdown(filterText = "") {
  const list = el("city-dropdown");
  const query = filterText.trim().toLowerCase();
  const currentVal = el("city-input").value.trim().toLowerCase();
  const matches = COMMON_CITIES.filter((c) => c.toLowerCase().includes(query));
  list.innerHTML = "";
  if (matches.length === 0) {
    list.classList.add("hidden");
    return;
  }
  matches.forEach((city) => {
    const isCurrent = city.toLowerCase() === currentVal;
    const item = document.createElement("div");
    item.className = `dropdown-item ${isCurrent ? "selected" : ""}`;
    item.setAttribute("role", "option");
    item.textContent = city;
    item.addEventListener("mousedown", (e) => {
      e.preventDefault();
      el("city-input").value = city;
      list.classList.add("hidden");
    });
    list.appendChild(item);
  });
  list.classList.remove("hidden");
}

function renderAllergenDropdown(filterText = "") {
  const list = el("allergen-dropdown");
  const query = filterText.trim().toLowerCase();
  const matches = COMMON_ALLERGENS.filter(
    (a) => a.label.toLowerCase().includes(query) || a.value.includes(query)
  );
  list.innerHTML = "";
  if (matches.length === 0) {
    list.classList.add("hidden");
    return;
  }
  matches.forEach((opt) => {
    const selected = state.selectedAllergens.includes(opt.value);
    const item = document.createElement("div");
    item.className = `dropdown-item ${selected ? "selected" : ""}`;
    item.textContent = opt.label;
    const mark = document.createElement("span");
    mark.textContent = selected ? "✓" : "+";
    item.appendChild(mark);
    item.addEventListener("mousedown", (e) => {
      e.preventDefault();
      if (selected) {
        state.selectedAllergens = state.selectedAllergens.filter((a) => a !== opt.value);
      } else {
        state.selectedAllergens.push(opt.value);
      }
      renderAllergenChips();
      renderAllergenDropdown(el("allergen-input").value);
    });
    list.appendChild(item);
  });
  list.classList.remove("hidden");
}

async function loadProfile() {
  if (!state.token) return;
  try {
    const profile = await apiFetch("/api/profile");
    if (profile.diet) el("diet-select").value = profile.diet;
    if (profile.city) el("city-input").value = profile.city;
    state.selectedAllergens = Array.isArray(profile.allergens)
      ? profile.allergens.map(normalizeAllergenTerm).filter(Boolean)
      : [];
    renderAllergenChips();
    el("budget-input").value =
      profile.default_budget !== null && profile.default_budget !== undefined
        ? profile.default_budget
        : "";
  } catch {
    // New users may not have a saved profile yet (404)
  }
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
  // Include any custom allergen text still typed in the input box
  const pendingAllergen = el("allergen-input").value.trim();
  if (pendingAllergen) {
    addAllergen(pendingAllergen);
  }
  const budgetVal = el("budget-input").value.trim();

  try {
    const saved = await apiFetch("/api/profile", {
      method: "POST",
      body: JSON.stringify({
        diet: el("diet-select").value,
        city: el("city-input").value.trim(),
        allergens: state.selectedAllergens,
        default_budget: budgetVal ? Number(budgetVal) : null,
      }),
    });
    state.selectedAllergens = saved.allergens || [];
    renderAllergenChips();
    appendMessage("assistant", "Profile updated. Genie will respect your updated preferences.");
  } catch (err) {
    showError("auth-error", err.message);
  }
}

function escapeHtml(raw) {
  return String(raw || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
}

function renderSafeMarkdown(rawText) {
  const escaped = escapeHtml(rawText);
  const lines = escaped.split(/\r?\n/);
  const htmlParts = [];
  let listType = null;
  let paragraphLines = [];

  const flushParagraph = () => {
    if (paragraphLines.length === 0) return;
    htmlParts.push(`<p>${paragraphLines.map(formatInlineMarkdown).join("<br>")}</p>`);
    paragraphLines = [];
  };

  const flushList = () => {
    if (!listType) return;
    htmlParts.push(`</${listType}>`);
    listType = null;
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      flushParagraph();
      flushList();
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      flushParagraph();
      flushList();
      const level = Math.min(4, Math.max(2, headingMatch[1].length));
      htmlParts.push(`<h${level}>${formatInlineMarkdown(headingMatch[2])}</h${level}>`);
      continue;
    }

    const ulMatch = trimmed.match(/^[-*•]\s+(.+)$/);
    if (ulMatch) {
      flushParagraph();
      if (listType !== "ul") {
        flushList();
        listType = "ul";
        htmlParts.push("<ul>");
      }
      htmlParts.push(`<li>${formatInlineMarkdown(ulMatch[1])}</li>`);
      continue;
    }

    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      flushParagraph();
      if (listType !== "ol") {
        flushList();
        listType = "ol";
        htmlParts.push("<ol>");
      }
      htmlParts.push(`<li>${formatInlineMarkdown(olMatch[1])}</li>`);
      continue;
    }

    flushList();
    paragraphLines.push(trimmed);
  }

  flushParagraph();
  flushList();
  return htmlParts.join("");
}

function getFoodEmoji(label) {
  const lower = (label || "").toLowerCase();
  if (/tea|coffee|lassi|juice|shake|chai|cola|drink|beverage/.test(lower)) return "🥤";
  if (/sweet|gulab|jamun|halwa|cake|ice|dessert|kheer|laddu|payasam/.test(lower)) return "🍨";
  if (/rice|biryani|pulao|khichdi|thali/.test(lower)) return "🍚";
  if (/dosa|idli|upma|uttapam|vada|samosa|pakora|chaat|snack|south/.test(lower)) return "🥞";
  if (/chinese|noodle|manchurian|fried/.test(lower)) return "🍜";
  return "🍛";
}

function isRestaurantMismatchError(message) {
  return /already contains items from restaurant/i.test(String(message || ""));
}

async function clearCartAndAddDish(dishId, dishName, feedbackEl) {
  if (!state.token || !dishId) return;
  const approved = window.confirm(
    `Clear your existing cart and add ${dishName}?`
  );
  if (!approved) return;

  if (feedbackEl) {
    feedbackEl.textContent = "Clearing cart...";
    feedbackEl.className = "card-add-feedback";
  }

  try {
    const currentCart = await apiFetch("/api/cart", { cache: "no-store" });
    const items = (currentCart && currentCart.items) || [];
    for (const item of items) {
      await apiFetch(`/api/cart/items/${encodeURIComponent(item.dish_id)}`, {
        method: "DELETE",
      });
    }
    const updatedCart = await apiFetch("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
    });
    renderCart(updatedCart);
    if (feedbackEl) {
      feedbackEl.textContent = `Added ${dishName}`;
      feedbackEl.className = "card-add-feedback success";
    }
  } catch (err) {
    if (feedbackEl) {
      feedbackEl.textContent = err.message;
      feedbackEl.className = "card-add-feedback error";
    } else {
      showError("chat-error", err.message);
    }
  }
}

function renderMismatchPrompt(dishId, dishName, feedbackEl) {
  feedbackEl.className = "card-add-feedback mismatch";
  feedbackEl.innerHTML = "";

  const msg = document.createElement("div");
  msg.className = "mismatch-msg";
  msg.textContent = "Your cart already has items from another restaurant.";

  const actions = document.createElement("div");
  actions.className = "mismatch-actions";

  const keepBtn = document.createElement("button");
  keepBtn.type = "button";
  keepBtn.className = "btn-outline small";
  keepBtn.textContent = "Keep Existing Cart";
  keepBtn.addEventListener("click", () => {
    feedbackEl.textContent = "";
    feedbackEl.className = "card-add-feedback";
  });

  const replaceBtn = document.createElement("button");
  replaceBtn.type = "button";
  replaceBtn.className = "btn-soft-orange small";
  replaceBtn.textContent = "Clear Cart & Add This Dish";
  replaceBtn.addEventListener("click", () => {
    clearCartAndAddDish(dishId, dishName, feedbackEl);
  });

  actions.appendChild(keepBtn);
  actions.appendChild(replaceBtn);
  feedbackEl.appendChild(msg);
  feedbackEl.appendChild(actions);
}

async function addDishToCartFromCard(dishId, dishName, btn, feedbackEl) {
  if (!state.token || !dishId) return;
  btn.disabled = true;
  if (feedbackEl) {
    feedbackEl.textContent = "Adding...";
    feedbackEl.className = "card-add-feedback";
  }
  try {
    const cart = await apiFetch("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
    });
    renderCart(cart);
    if (feedbackEl) {
      feedbackEl.textContent = `Added ${dishName}`;
      feedbackEl.className = "card-add-feedback success";
    }
  } catch (err) {
    if (feedbackEl && isRestaurantMismatchError(err.message)) {
      renderMismatchPrompt(dishId, dishName, feedbackEl);
    } else if (feedbackEl) {
      feedbackEl.textContent = err.message;
      feedbackEl.className = "card-add-feedback error";
    } else {
      showError("chat-error", err.message);
    }
  } finally {
    btn.disabled = false;
  }
}

function renderChatRestaurantCards(restaurants) {
  const grid = document.createElement("div");
  grid.className = "chat-card-grid";
  restaurants.forEach((rest) => {
    const card = document.createElement("div");
    card.className = "chat-rest-card";

    const iconArea = document.createElement("div");
    iconArea.className = "chat-card-icon-area";
    iconArea.innerHTML = `<span class="chat-card-emoji" aria-hidden="true">${getFoodEmoji(rest.cuisine)}</span>`;

    const body = document.createElement("div");
    body.className = "chat-card-body";

    const nameEl = document.createElement("div");
    nameEl.className = "chat-card-title";
    nameEl.textContent = rest.name;

    const cuisineEl = document.createElement("div");
    cuisineEl.className = "chat-card-sub";
    cuisineEl.textContent = rest.cuisine || "";

    const metaEl = document.createElement("div");
    metaEl.className = "chat-card-meta";
    const ratingText = rest.rating != null ? `★ ${rest.rating}` : "";
    const etaText = rest.estimated_eta_minutes != null ? `${rest.estimated_eta_minutes} mins` : "";
    metaEl.textContent = [ratingText, etaText].filter(Boolean).join(" · ");

    const footerEl = document.createElement("div");
    footerEl.className = "chat-card-footer";
    if (rest.min_dish_price != null) {
      const priceEl = document.createElement("span");
      priceEl.className = "chat-card-price";
      priceEl.textContent = `From ₹${rest.min_dish_price}`;
      footerEl.appendChild(priceEl);
    }
    const menuBtn = document.createElement("button");
    menuBtn.type = "button";
    menuBtn.className = "btn-soft-orange small";
    menuBtn.textContent = "View Menu";
    menuBtn.addEventListener("click", () => {
      if (state.isSending) return;
      state.lastInputWasVoice = false;
      sendChatMessage(`Show me the menu for ${rest.name} (${rest.id})`);
    });
    footerEl.appendChild(menuBtn);

    body.appendChild(nameEl);
    body.appendChild(cuisineEl);
    body.appendChild(metaEl);
    body.appendChild(footerEl);

    card.appendChild(iconArea);
    card.appendChild(body);
    grid.appendChild(card);
  });
  return grid;
}

function renderChatMenuCards(menu) {
  const dishes = (menu && menu.dishes) || [];
  const grid = document.createElement("div");
  grid.className = "chat-card-grid";

  dishes.forEach((dish) => {
    const card = document.createElement("div");
    card.className = "chat-dish-card";

    const iconArea = document.createElement("div");
    iconArea.className = "chat-card-icon-area";
    iconArea.innerHTML = `<span class="chat-card-emoji" aria-hidden="true">${getFoodEmoji(dish.name)}</span>`;

    const addBtn = document.createElement("button");
    addBtn.type = "button";
    addBtn.className = "chat-dish-add-btn";
    addBtn.setAttribute("aria-label", `Add ${dish.name} to cart`);
    addBtn.title = `Add ${dish.name} to cart`;
    addBtn.textContent = "+";
    iconArea.appendChild(addBtn);

    const body = document.createElement("div");
    body.className = "chat-card-body";

    const nameEl = document.createElement("div");
    nameEl.className = "chat-card-title";
    nameEl.textContent = dish.name;

    const priceRow = document.createElement("div");
    priceRow.className = "chat-card-footer";
    const priceEl = document.createElement("span");
    priceEl.className = "chat-card-price";
    priceEl.textContent = `₹${dish.price}`;

    const badges = document.createElement("span");
    badges.className = "chat-diet-badges";
    const vt = (dish.veg_type || "veg").toLowerCase();
    const vtPill = document.createElement("span");
    vtPill.className = `diet-pill ${vt}`;
    vtPill.textContent = vt;
    badges.appendChild(vtPill);
    if (dish.jain_friendly) {
      const jainPill = document.createElement("span");
      jainPill.className = "diet-pill jain";
      jainPill.textContent = "Jain";
      badges.appendChild(jainPill);
    }
    priceRow.appendChild(priceEl);
    priceRow.appendChild(badges);

    const infoEl = document.createElement("div");
    infoEl.className = "chat-card-sub";
    const allergens = Array.isArray(dish.allergens)
      ? (dish.allergens.length ? dish.allergens.join(", ") : "None listed")
      : "Allergen information unknown";
    infoEl.textContent = `Spice ${dish.spice_level}/5 · Allergens: ${allergens}`;

    const feedbackEl = document.createElement("div");
    feedbackEl.className = "card-add-feedback";

    addBtn.addEventListener("click", () => addDishToCartFromCard(dish.id, dish.name, addBtn, feedbackEl));

    body.appendChild(nameEl);
    body.appendChild(priceRow);
    body.appendChild(infoEl);
    body.appendChild(feedbackEl);

    card.appendChild(iconArea);
    card.appendChild(body);
    grid.appendChild(card);
  });
  return grid;
}

function summarizeTextWithoutDuplicateList(text, fallbackIntro) {
  const lines = String(text || "").split(/\r?\n/);
  const kept = [];
  let inList = false;
  for (const line of lines) {
    const trimmed = line.trim();
    if (/^(\d+\.\s+|[-*•]\s+)/.test(trimmed)) {
      inList = true;
      continue;
    }
    if (inList && /^\s{2,}/.test(line)) {
      continue;
    }
    inList = false;
    if (trimmed) kept.push(trimmed);
  }
  return kept.length > 0 ? kept.join("\n\n") : fallbackIntro;
}

function appendMessage(role, text, options = {}) {
  const container = el("chat-messages");
  const div = document.createElement("div");
  div.className = `message ${role}`;

  const roleEl = document.createElement("div");
  roleEl.className = "msg-role";
  roleEl.textContent = role === "user" ? "You" : "Genie";

  const hasRestCards = role === "assistant" && Array.isArray(options.restaurants) && options.restaurants.length > 0;
  const hasMenuCards = role === "assistant" && options.menu && Array.isArray(options.menu.dishes) && options.menu.dishes.length > 0;

  let displayText = text;
  if (hasRestCards) {
    displayText = summarizeTextWithoutDuplicateList(
      text,
      `Found ${options.restaurants.length} restaurant(s):`
    );
  } else if (hasMenuCards) {
    const restName = (options.menu.restaurant && options.menu.restaurant.name) || "this restaurant";
    displayText = summarizeTextWithoutDuplicateList(
      text,
      `Menu for ${restName}:`
    );
  }

  const bodyEl = document.createElement("div");
  if (role === "assistant") {
    bodyEl.className = "msg-body markdown-body";
    bodyEl.innerHTML = renderSafeMarkdown(displayText);
  } else {
    bodyEl.className = "msg-body";
    bodyEl.textContent = displayText;
  }

  div.appendChild(roleEl);
  div.appendChild(bodyEl);

  if (hasRestCards) {
    div.appendChild(renderChatRestaurantCards(options.restaurants));
  }
  if (hasMenuCards) {
    div.appendChild(renderChatMenuCards(options.menu));
  }

  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

function getFoodCategoryIcon(label) {
  const lower = (label || "").toLowerCase();
  if (/tea|coffee|lassi|juice|shake|chai|cola|drink|beverage/.test(lower)) {
    return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 8h1a4 4 0 1 1 0 8h-1"></path><path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z"></path></svg>';
  }
  if (/sweet|gulab|jamun|halwa|cake|ice|dessert|kheer|laddu|payasam/.test(lower)) {
    return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a4 4 0 0 0-4 4v2h8V6a4 4 0 0 0-4-4Z"></path><path d="M5 10h14l-1.5 10h-11Z"></path></svg>';
  }
  if (/rice|biryani|pulao|khichdi|thali/.test(lower)) {
    return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12h16a8 8 0 0 1-16 0Z"></path><path d="M7 12c0-2.5 2.2-4.5 5-4.5s5 2 5 4.5"></path></svg>';
  }
  if (/dosa|idli|upma|uttapam|vada|samosa|pakora|chaat|snack/.test(lower)) {
    return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8"></circle><circle cx="12" cy="12" r="3"></circle></svg>';
  }
  return '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11h18"></path><path d="M5 11a7 7 0 0 1 14 0"></path><path d="M6 15h12l-1 4H7z"></path></svg>';
}

function renderCart(cart) {
  const box = el("cart-content");
  if (!cart || !cart.items || cart.items.length === 0) {
    box.className = "cart-content empty-state";
    box.innerHTML =
      '<div class="cart-empty-box"><span class="food-cat-icon" aria-hidden="true">' +
      '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      '<circle cx="9" cy="21" r="1"></circle><circle cx="20" cy="21" r="1"></circle>' +
      '<path d="M1 1h4l2.7 13.4a2 2 0 0 0 2 1.6h9.7a2 2 0 0 0 2-1.6L23 6H6"></path></svg>' +
      '</span><span>Your cart is empty. Ask Genie or browse menus to add dishes.</span></div>';
    return;
  }

  hideOrderSuccessBanner();
  const clearMsg = el("cart-clear-msg");
  if (clearMsg) {
    clearMsg.textContent = "";
    clearMsg.classList.add("hidden");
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

    const iconWrap = document.createElement("span");
    iconWrap.className = "food-cat-icon";
    iconWrap.setAttribute("aria-hidden", "true");
    iconWrap.innerHTML = getFoodCategoryIcon(item.dish_name);

    const info = document.createElement("div");
    info.className = "cart-item-info";
    const nameEl = document.createElement("div");
    nameEl.className = "cart-item-name";
    nameEl.textContent = item.dish_name;
    const metaEl = document.createElement("div");
    metaEl.className = "cart-item-meta";
    metaEl.textContent = `Qty: ${item.quantity} × ₹${item.unit_price}`;
    info.appendChild(nameEl);
    info.appendChild(metaEl);

    const lineTotal = document.createElement("div");
    lineTotal.className = "cart-item-total";
    lineTotal.textContent = `₹${item.line_total}`;

    row.appendChild(iconWrap);
    row.appendChild(info);
    row.appendChild(lineTotal);
    box.appendChild(row);
  });

  const summaryBox = document.createElement("div");
  summaryBox.className = "cart-summary-box";
  const deliveryFee = Number(cart.delivery_fee || 0);
  summaryBox.innerHTML =
    `<div class="cart-summary-row"><span>Subtotal</span><span>₹${cart.subtotal}</span></div>` +
    `<div class="cart-summary-row"><span>Delivery Fee</span><span>₹${deliveryFee}</span></div>` +
    `<div class="cart-summary-row grand-total"><span>Total</span><span>₹${cart.total}</span></div>`;
  box.appendChild(summaryBox);
}

function renderOrderPreview(preview, requiresConfirmation, requiresHighValue) {
  const card = el("preview-card");
  const content = el("preview-content");
  const btn = el("confirm-order-btn");

  if (!preview && !requiresConfirmation) {
    content.innerHTML = "";
    btn.disabled = true;
    card.classList.add("hidden");
    return;
  }

  card.classList.remove("hidden");
  btn.disabled = state.isConfirming;
  switchSidebarTab("cart");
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
    const cart = await apiFetch("/api/cart", { cache: "no-store" });
    renderCart(cart);
  } catch (err) {
    showError("chat-error", err.message);
  }
}

async function clearCurrentCart() {
  if (!state.token) return;
  const approved = window.confirm(
    "Are you sure you want to clear all items from your cart?"
  );
  if (!approved) return;

  showError("chat-error", "");
  try {
    const currentCart = await apiFetch("/api/cart", { cache: "no-store" });
    const items = (currentCart && currentCart.items) || [];
    for (const item of items) {
      await apiFetch(`/api/cart/items/${encodeURIComponent(item.dish_id)}`, {
        method: "DELETE",
      });
    }
    renderCart({ items: [], subtotal: 0, total: 0 });
    renderOrderPreview(null, false, false);
    const clearMsg = el("cart-clear-msg");
    if (clearMsg) {
      clearMsg.textContent = "Cart cleared successfully.";
      clearMsg.classList.remove("hidden");
    }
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
    } else {
      renderOrderPreview(null, false, false);
    }
  } catch (err) {
    showError("chat-error", err.message);
  }
}

function didPlaceOrderSucceed(toolTrace) {
  return (toolTrace || []).some(
    (t) => t && t.tool === "place_order" && t.status === "success"
  );
}

function hideOrderSuccessBanner() {
  const banner = el("order-status-banner");
  if (!banner) return;
  banner.textContent = "";
  banner.classList.add("hidden");
}

function showOrderSuccessBanner(data) {
  const banner = el("order-status-banner");
  if (!banner) return;
  const placeEntry = (data.tool_trace || []).find(
    (t) => t && t.tool === "place_order" && t.status === "success"
  );
  const summary = (placeEntry && placeEntry.summary) || "";
  const combined = `${data.reply || ""} ${summary}`;
  const idMatch = combined.match(/order\s*#?\s*(\d+)/i);
  const totalMatch = combined.match(/₹\s*([\d,]+(?:\.\d{1,2})?)/);
  const statusMatch = combined.match(/status:\s*([A-Z_]+)/i);

  const orderLabel = idMatch ? `Order #${idMatch[1]}` : "Order";
  const parts = [`${orderLabel} placed successfully!`];
  if (totalMatch) parts.push(`Total: ₹${totalMatch[1]}`);
  if (statusMatch) parts.push(`Status: ${statusMatch[1].toUpperCase()}`);
  banner.textContent = parts.join(" | ");
  banner.classList.remove("hidden");
}

function applyGenieTurnResult(data) {
  state.sessionId = data.session_id;
  state.lastAssistantReply = data.reply || "";
  el("voice-replay-btn").disabled = !state.lastAssistantReply;
  appendMessage("assistant", data.reply, {
    restaurants: data.restaurants,
    menu: data.menu,
  });
  if (Array.isArray(data.tool_trace) && data.tool_trace.length > 0) {
    renderToolTrace(data.tool_trace);
  } else if (state.currentTurnTrace.length === 0) {
    renderToolTrace([]);
  }

  if (state.lastInputWasVoice && !state.voiceMuted && state.lastAssistantReply) {
    speakText(state.lastAssistantReply);
  }
  state.lastInputWasVoice = false;

  if ((data.tool_trace || []).some((t) => t && ["place_order", "track_order", "cancel_order"].includes(t.tool))) {
    refreshOrderHistory();
  }

  if (didPlaceOrderSucceed(data.tool_trace)) {
    renderCart({ items: [], subtotal: 0, total: 0 });
    renderOrderPreview(null, false, false);
    showOrderSuccessBanner(data);
    switchSidebarTab("cart");
    return;
  }

  renderCart(data.cart);
  renderOrderPreview(
    data.order_preview,
    data.requires_confirmation,
    data.requires_high_value_confirmation
  );
}

async function sendChatMessage(messageText) {
  if (state.isSending) return;
  state.isSending = true;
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

    if (buffer.trim()) {
      const evt = JSON.parse(buffer.trim());
      if (evt.type === "trace") {
        upsertTraceEntry(evt.entry);
      } else if (evt.type === "done") {
        finalData = evt.data;
      } else if (evt.type === "error") {
        throw new Error(evt.detail || "Genie request failed");
      }
    }

    if (finalData) {
      applyGenieTurnResult(finalData);
    }
  } catch (err) {
    showError("chat-error", err.message);
  } finally {
    state.isSending = false;
    el("loading-indicator").classList.add("hidden");
    el("send-btn").disabled = false;
  }
}

async function confirmPreviewedOrder() {
  if (!state.sessionId || state.isConfirming) return;
  state.isConfirming = true;
  showError("chat-error", "");
  renderToolTrace([]);
  el("loading-indicator").classList.remove("hidden");
  el("confirm-order-btn").disabled = true;

  let keepDisabled = false;
  try {
    const data = await apiFetch(`/api/genie/sessions/${state.sessionId}/confirm`, {
      method: "POST",
    });
    applyGenieTurnResult(data);
    keepDisabled = didPlaceOrderSucceed(data.tool_trace) || !data.requires_confirmation;
  } catch (err) {
    showError("chat-error", err.message);
  } finally {
    state.isConfirming = false;
    el("loading-indicator").classList.add("hidden");
    el("confirm-order-btn").disabled = keepDisabled;
  }
}

el("login-btn").addEventListener("click", () => handleAuth("/api/auth/login"));
el("signup-btn").addEventListener("click", () => handleAuth("/api/auth/signup"));
el("save-profile-btn").addEventListener("click", saveProfile);
el("refresh-cart-btn").addEventListener("click", refreshCart);
el("clear-cart-btn").addEventListener("click", clearCurrentCart);
el("confirm-order-btn").addEventListener("click", confirmPreviewedOrder);

// City searchable combobox events: show all cities on focus/click, filter while typing
el("city-input").addEventListener("focus", () => renderCityDropdown(""));
el("city-input").addEventListener("click", () => renderCityDropdown(""));
el("city-input").addEventListener("input", () => renderCityDropdown(el("city-input").value));
el("city-input").addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    el("city-dropdown").classList.add("hidden");
  }
});
el("city-toggle-btn").addEventListener("mousedown", (e) => {
  e.preventDefault();
  const list = el("city-dropdown");
  if (list.classList.contains("hidden")) {
    renderCityDropdown("");
    el("city-input").focus();
  } else {
    list.classList.add("hidden");
  }
});
document.addEventListener("click", (e) => {
  if (!el("city-combobox").contains(e.target)) {
    el("city-dropdown").classList.add("hidden");
  }
  if (!el("allergen-picker").contains(e.target)) {
    el("allergen-dropdown").classList.add("hidden");
  }
});

// Allergen searchable multi-select & custom entry events
el("allergen-input").addEventListener("focus", () => renderAllergenDropdown(el("allergen-input").value));
el("allergen-input").addEventListener("input", () => renderAllergenDropdown(el("allergen-input").value));
el("allergen-input").addEventListener("blur", () => {
  setTimeout(() => el("allergen-dropdown").classList.add("hidden"), 150);
});
el("allergen-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    addAllergen(el("allergen-input").value);
  }
});
el("add-allergen-btn").addEventListener("click", () => addAllergen(el("allergen-input").value));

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
  state.lastInputWasVoice = false;
  el("chat-input").value = "";
  sendChatMessage(text);
});

// --- Browser Voice Assistant (Web Speech API + SpeechSynthesis) ---
function getSpeechRecognitionCtor() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function isSpeechSynthesisSupported() {
  return "speechSynthesis" in window && typeof window.SpeechSynthesisUtterance !== "undefined";
}

function stopSpeaking() {
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  el("voice-stop-speak-btn").classList.add("hidden");
}

function cleanTextForSpeech(text) {
  if (!text) return "";
  return String(text)
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^\s{0,3}#{1,6}\s+/gm, "")
    .replace(/^\s*[-*•]+\s+/gm, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/__([^_]+)__/g, "$1")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1$2")
    .replace(/(^|[^_])_([^_\n]+)_/g, "$1$2")
    .replace(/\n{2,}/g, ". ")
    .replace(/\s+/g, " ")
    .trim();
}

function speakText(text, force = false) {
  if (!text || !isSpeechSynthesisSupported()) return;
  if (state.voiceMuted && !force) return;
  const spokenText = cleanTextForSpeech(text);
  if (!spokenText) return;
  window.speechSynthesis.cancel();
  const utterance = new window.SpeechSynthesisUtterance(spokenText);
  utterance.lang = "en-IN";
  utterance.onstart = () => el("voice-stop-speak-btn").classList.remove("hidden");
  utterance.onend = () => el("voice-stop-speak-btn").classList.add("hidden");
  utterance.onerror = () => el("voice-stop-speak-btn").classList.add("hidden");
  window.speechSynthesis.speak(utterance);
}

function toggleVoiceMute() {
  state.voiceMuted = !state.voiceMuted;
  el("voice-mute-btn").textContent = state.voiceMuted ? "🔇 Muted" : "🔊 Voice On";
  if (state.voiceMuted) {
    stopSpeaking();
  }
}

function replayLastResponse() {
  if (!state.lastAssistantReply) return;
  speakText(state.lastAssistantReply, true);
}

function setTranscriptVisible(visible) {
  const input = el("voice-transcript-input");
  const wave = el("voice-waveform");
  const toggleBtn = el("voice-transcript-toggle");
  if (visible) {
    input.classList.remove("hidden");
    wave.classList.add("hidden");
    toggleBtn.textContent = "Hide live transcription";
  } else {
    input.classList.add("hidden");
    wave.classList.remove("hidden");
    toggleBtn.textContent = "Click to see live transcription";
  }
}

function stopRecognitionOnly() {
  if (state.voiceRecognition) {
    try {
      state.voiceRecognition.stop();
    } catch {
      // Ignore already-stopped errors
    }
    state.voiceRecognition = null;
  }
  state.voiceListening = false;
  el("voice-waveform").classList.remove("active");
}

function closeVoiceBar() {
  stopRecognitionOnly();
  state.voiceTranscriptFinal = "";
  el("voice-transcript-input").value = "";
  el("voice-bar").classList.add("hidden");
  el("chat-form").classList.remove("hidden");
}

function startVoiceListening() {
  if (!state.token) return;
  showError("chat-error", "");
  stopSpeaking();
  el("chat-form").classList.add("hidden");
  el("voice-bar").classList.remove("hidden");
  state.voiceTranscriptFinal = "";
  el("voice-transcript-input").value = "";

  const SpeechRecognitionCtor = getSpeechRecognitionCtor();
  if (!SpeechRecognitionCtor) {
    el("voice-status").textContent =
      "Voice recognition is not supported in this browser. Type your message below or use text chat.";
    setTranscriptVisible(true);
    el("voice-stop-btn").disabled = true;
    el("voice-transcript-input").focus();
    return;
  }

  setTranscriptVisible(true);
  el("voice-stop-btn").disabled = false;
  el("voice-status").textContent = "Listening... speak now";
  el("voice-waveform").classList.add("active");

  const recognition = new SpeechRecognitionCtor();
  recognition.lang = "en-IN";
  recognition.continuous = true;
  recognition.interimResults = true;
  state.voiceRecognition = recognition;
  state.voiceListening = true;

  recognition.onresult = (event) => {
    let finalText = state.voiceTranscriptFinal;
    let interimText = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const piece = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalText = `${finalText} ${piece}`.trim();
      } else {
        interimText = `${interimText} ${piece}`.trim();
      }
    }
    state.voiceTranscriptFinal = finalText;
    const combined = [finalText, interimText].filter(Boolean).join(" ").trim();
    el("voice-transcript-input").value = combined;
  };

  recognition.onerror = (event) => {
    stopRecognitionOnly();
    el("voice-status").textContent =
      event.error === "not-allowed"
        ? "Microphone permission denied. You can type below or use text chat."
        : "Voice capture stopped. Review/edit your text below or send.";
  };

  recognition.onend = () => {
    state.voiceListening = false;
    el("voice-waveform").classList.remove("active");
    if (!el("voice-bar").classList.contains("hidden")) {
      el("voice-status").textContent = "Recording stopped. Review or edit text, then send.";
    }
  };

  try {
    recognition.start();
  } catch {
    stopRecognitionOnly();
    el("voice-status").textContent = "Could not start microphone. Type below or use text chat.";
  }
}

function stopVoiceListening() {
  stopRecognitionOnly();
  el("voice-status").textContent = "Recording stopped. Review or edit text, then send.";
  setTranscriptVisible(true);
  el("voice-transcript-input").focus();
}

function submitVoiceTranscript() {
  stopRecognitionOnly();
  const text = el("voice-transcript-input").value.trim();
  if (!text) {
    el("voice-status").textContent = "Speak or type a message before sending.";
    return;
  }
  closeVoiceBar();
  state.lastInputWasVoice = true;
  sendChatMessage(text);
}

el("voice-mic-btn").addEventListener("click", startVoiceListening);
el("voice-mode-btn").addEventListener("click", startVoiceListening);
el("voice-cancel-btn").addEventListener("click", closeVoiceBar);
el("voice-stop-btn").addEventListener("click", stopVoiceListening);
el("voice-send-btn").addEventListener("click", submitVoiceTranscript);
el("voice-transcript-toggle").addEventListener("click", () => {
  const isHidden = el("voice-transcript-input").classList.contains("hidden");
  setTranscriptVisible(isHidden);
});
el("voice-transcript-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    submitVoiceTranscript();
  } else if (e.key === "Escape") {
    closeVoiceBar();
  }
});
el("voice-mute-btn").addEventListener("click", toggleVoiceMute);
el("voice-replay-btn").addEventListener("click", replayLastResponse);
el("voice-stop-speak-btn").addEventListener("click", stopSpeaking);

function togglePasswordVisibility() {
  const input = el("password-input");
  const btn = el("password-toggle-btn");
  if (!input || !btn) return;
  const showing = input.type === "text";
  input.type = showing ? "password" : "text";
  const label = showing ? "Show password" : "Hide password";
  btn.setAttribute("aria-label", label);
  btn.setAttribute("aria-pressed", showing ? "false" : "true");
  btn.setAttribute("title", label);
  btn.innerHTML = showing
    ? '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>'
    : '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"></path><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"></path><line x1="1" y1="1" x2="23" y2="23"></line></svg>';
}

el("password-toggle-btn").addEventListener("click", togglePasswordVisibility);

// --- Navigation & Auth View Switching ---
el("brand-home-btn").addEventListener("click", () => {
  showView(state.token ? "dashboard" : "landing");
});
el("nav-home-btn").addEventListener("click", () => showView("landing"));
el("nav-login-btn").addEventListener("click", () => {
  setAuthMode("login");
  showView("auth");
});
el("nav-signup-btn").addEventListener("click", () => {
  setAuthMode("signup");
  showView("auth");
});
el("landing-get-started-btn").addEventListener("click", () => {
  if (state.token) {
    showView("dashboard");
    return;
  }
  setAuthMode("signup");
  showView("auth");
});
el("landing-login-btn").addEventListener("click", () => {
  setAuthMode("login");
  showView("auth");
});
el("landing-signup-btn").addEventListener("click", () => {
  setAuthMode("signup");
  showView("auth");
});
el("auth-tab-login").addEventListener("click", () => setAuthMode("login"));
el("auth-tab-signup").addEventListener("click", () => setAuthMode("signup"));
el("auth-switch-link").addEventListener("click", () => {
  const showingSignup = !el("signup-btn").classList.contains("hidden");
  setAuthMode(showingSignup ? "login" : "signup");
});

// --- Order History (uses GET /api/orders and DELETE /api/orders/history) ---
function renderOrderHistory(historyData) {
  const placedEl = el("total-placed-count");
  const cancelledEl = el("total-cancelled-count");
  if (placedEl) placedEl.textContent = String((historyData && historyData.total_placed) || 0);
  if (cancelledEl) cancelledEl.textContent = String((historyData && historyData.total_cancelled) || 0);

  const box = el("order-history-content");
  if (!box) return;
  const orders = (historyData && historyData.orders) || [];

  if (orders.length === 0) {
    box.className = "order-history-content empty-state";
    box.textContent = "No orders yet.";
    return;
  }

  box.className = "order-history-content";
  box.innerHTML = "";
  orders.forEach((order) => {
    const row = document.createElement("div");
    row.className = "order-history-item";

    const top = document.createElement("div");
    top.className = "order-history-top";
    const title = document.createElement("strong");
    title.textContent = `Order #${order.order_id} · ${order.restaurant_name || order.restaurant_id}`;
    const badge = document.createElement("span");
    const st = String(order.status || "PLACED").toUpperCase();
    badge.className = `badge status-${st.toLowerCase()}`;
    badge.textContent = st;
    top.appendChild(title);
    top.appendChild(badge);

    const meta = document.createElement("div");
    meta.className = "order-history-meta";
    const dateStr = order.created_at ? new Date(order.created_at).toLocaleString() : "";
    meta.textContent = `₹${order.total_amount}${dateStr ? ` · ${dateStr}` : ""}`;

    row.appendChild(top);
    row.appendChild(meta);
    box.appendChild(row);
  });
}

async function refreshOrderHistory() {
  if (!state.token) return;
  try {
    const data = await apiFetch("/api/orders", { cache: "no-store" });
    renderOrderHistory(data);
  } catch (err) {
    showError("chat-error", err.message);
  }
}

async function clearOrderHistory() {
  if (!state.token) return;
  const confirmed = window.confirm(
    "Clear older completed and cancelled orders? Your latest 3 orders, active orders, and lifetime counts will be preserved."
  );
  if (!confirmed) return;
  try {
    const data = await apiFetch("/api/orders/history", { method: "DELETE" });
    renderOrderHistory(data);
  } catch (err) {
    showError("chat-error", err.message);
  }
}

function switchSidebarTab(tabName) {
  const tabs = [
    { name: "cart", btn: "tab-btn-cart", panel: "tab-panel-cart" },
    { name: "trace", btn: "tab-btn-trace", panel: "tab-panel-trace" },
    { name: "history", btn: "tab-btn-history", panel: "tab-panel-history" },
  ];
  tabs.forEach((t) => {
    const isActive = t.name === tabName;
    const btn = el(t.btn);
    const panel = el(t.panel);
    if (btn) {
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", isActive ? "true" : "false");
    }
    if (panel) {
      panel.classList.toggle("hidden", !isActive);
    }
  });
}

el("tab-btn-cart").addEventListener("click", () => switchSidebarTab("cart"));
el("tab-btn-trace").addEventListener("click", () => switchSidebarTab("trace"));
el("tab-btn-history").addEventListener("click", () => switchSidebarTab("history"));

el("refresh-orders-btn").addEventListener("click", refreshOrderHistory);
el("clear-history-btn").addEventListener("click", clearOrderHistory);
