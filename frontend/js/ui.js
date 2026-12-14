/** Application UI controller, state sync, shelf mini-map, search, and product drawer. */

import {
  addProduct,
  addShelf,
  createDemoSession,
  createStore,
  deleteDemoSession,
  deleteProduct,
  deleteShelf,
  fetchConfig,
  fetchCurrentUser,
  getAuthToken,
  getDemoSessionId,
  getSavedStoreId,
  listStores,
  loginManager,
  searchProducts,
  setApiLifecycleHandlers,
  setAuthToken,
  setDemoSessionId,
  setSavedStoreId,
  updateProduct,
  updateShelf,
} from "./api.js";
import { StoreMapCanvas } from "./canvas.js";
import {
  ALERT_TYPES,
  CANVAS_CONFIG,
  DRAWER_TABS,
  ERROR_CODES,
  EXPIRY_STATUS,
  HTTP_STATUS,
  PRODUCT_POS_LIMITS,
  PRODUCT_ROW_FILTERS,
  ROTATION_CONFIG,
  RUNTIME_CONFIG,
  SHELF_SHAPES,
  STORAGE_KEYS,
  TEXT_LIMITS,
  THEME_MODES,
  TIME_UNITS,
  UI_TIMERS,
  applyServerConfig,
} from "./constants.js";
import {
  findNearestFreeShelfRect,
  formatDate,
  formatDurationShort,
  formatPosCoord,
  getProductExpiryInfo,
  getProductSlotLabel,
  hideAlert,
  setLoading,
  showAlert,
  snapToGrid,
  triggerHaptic,
  validateLoginForm,
  validateProductForm,
  validateShelfForm,
  validateShelfInStore,
  validateStoreForm,
} from "./helpers.js";

const FOCUSABLE_SELECTOR = [
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(", ");

const state = {
  theme: THEME_MODES.LIGHT,
  user: null,
  demoStatus: null,
  demoExpiresAtMs: null,
  stores: [],
  activeStoreId: null,
  selectedShelfNumber: null,
  selectedProductId: null,
  productRowFilter: PRODUCT_ROW_FILTERS.ALL,
  activeDrawerTab: DRAWER_TABS.PRODUCTS,
  editingProductId: null,
  isEditMode: false,
  snapToGrid: true,
  lastLayoutUndo: null,
  isActionLocked: false,
  savingShelvesCount: 0,
  confirmCallback: null,
  lastFocusedBeforeModal: null,
  lastFocusedBeforeDrawer: null,
};

let mapCanvas = null;
let demoTickTimer = null;
let searchDebounceTimer = null;
let searchAbortController = null;
let nudgeCommitTimer = null;
let nudgeOriginSnapshot = null;

function getEl(id) {
  return document.getElementById(id);
}

function getActiveStore() {
  return state.stores.find((store) => store.supermarket_id === state.activeStoreId) || null;
}

function getSelectedShelf() {
  const store = getActiveStore();
  if (!store || state.selectedShelfNumber === null) {
    return null;
  }
  return (store.shelves || []).find((shelf) => shelf.shelf_number === state.selectedShelfNumber) || null;
}

function captureShelfSnapshot(shelf) {
  return {
    label: shelf.label,
    x: shelf.x,
    y: shelf.y,
    width: shelf.width,
    height: shelf.height,
    shape: shelf.shape || SHELF_SHAPES.RECTANGLE,
    rotation: shelf.rotation ?? 0,
  };
}

function recordLayoutUndo(storeId, shelfNumber, previousSnapshot) {
  state.lastLayoutUndo = {
    supermarketId: storeId,
    shelfNumber,
    previous: previousSnapshot,
  };
  renderModeControls();
}

function clearLayoutUndoIfStale(storeId = null, shelfNumber = null) {
  if (!state.lastLayoutUndo) {
    return;
  }
  if (storeId !== null && state.lastLayoutUndo.supermarketId !== storeId) {
    state.lastLayoutUndo = null;
  } else if (shelfNumber !== null && state.lastLayoutUndo.shelfNumber === shelfNumber) {
    state.lastLayoutUndo = null;
  }
  renderModeControls();
}

function clearPendingNudgeTimer() {
  if (nudgeCommitTimer !== null) {
    window.clearTimeout(nudgeCommitTimer);
    nudgeCommitTimer = null;
  }
  nudgeOriginSnapshot = null;
}

function getExpiryCssClass(status) {
  if (status === EXPIRY_STATUS.EXPIRED) {
    return "is-expired";
  }
  if (status === EXPIRY_STATUS.SOON) {
    return "is-soon";
  }
  return "is-ok";
}

function getSavedTheme() {
  const saved = window.localStorage.getItem(STORAGE_KEYS.THEME);
  if (saved === THEME_MODES.LIGHT || saved === THEME_MODES.DARK) {
    return saved;
  }
  return null;
}

function resolveInitialTheme() {
  const saved = getSavedTheme();
  if (saved) {
    return saved;
  }
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    return THEME_MODES.DARK;
  }
  return THEME_MODES.LIGHT;
}

function renderThemeToggle(themeMode) {
  const btn = getEl("btn-theme-toggle");
  const sunIcon = getEl("icon-theme-sun");
  const moonIcon = getEl("icon-theme-moon");
  const labelEl = getEl("theme-toggle-label");
  if (!btn || !sunIcon || !moonIcon || !labelEl) {
    return;
  }
  const isDark = themeMode === THEME_MODES.DARK;
  sunIcon.hidden = !isDark;
  moonIcon.hidden = isDark;
  labelEl.textContent = isDark ? "Light" : "Dark";
  btn.setAttribute("aria-pressed", isDark ? "true" : "false");
  btn.setAttribute("aria-label", isDark ? "Switch to light theme" : "Switch to dark theme");
}

function applyTheme(themeMode, { persist = false } = {}) {
  const nextTheme = themeMode === THEME_MODES.DARK ? THEME_MODES.DARK : THEME_MODES.LIGHT;
  state.theme = nextTheme;
  document.documentElement.setAttribute("data-theme", nextTheme);
  if (persist) {
    window.localStorage.setItem(STORAGE_KEYS.THEME, nextTheme);
  }
  renderThemeToggle(nextTheme);
  if (mapCanvas) {
    mapCanvas.setTheme(nextTheme);
  }
}

function renderDragHud(preview) {
  const chip = getEl("map-hud-chip");
  if (!chip) {
    return;
  }
  if (!preview || !preview.rect) {
    chip.hidden = true;
    chip.classList.remove("is-invalid");
    return;
  }
  const { x, y, width, height } = preview.rect;
  const unit = RUNTIME_CONFIG.coordinate_unit;
  const base = `(${x}${unit}, ${y}${unit} · ${width}×${height}${unit})`;
  chip.textContent = preview.isValid ? base : `${base} · Conflict`;
  chip.classList.toggle("is-invalid", !preview.isValid);
  chip.hidden = false;
}

function updateDemoStatus(demoStatus) {
  if (!demoStatus) {
    return;
  }
  state.demoStatus = demoStatus;
  state.demoExpiresAtMs =
    Date.now() + Math.max(0, demoStatus.expires_in_seconds) * TIME_UNITS.MS_PER_SECOND;
  renderTopBarStatus();
}

function renderTopBarStatus() {
  const authLabel = getEl("auth-action-label");
  const userBadge = getEl("user-badge");
  const demoBadge = getEl("demo-badge");

  if (state.user) {
    authLabel.textContent = "Sign Out";
    userBadge.textContent = `${state.user.username} (${state.user.role})`;
    userBadge.hidden = false;
    demoBadge.hidden = true;
    return;
  }

  authLabel.textContent = "Sign In";
  userBadge.hidden = true;
  if (!state.demoStatus) {
    demoBadge.hidden = true;
    return;
  }

  const remainingSeconds =
    state.demoExpiresAtMs === null
      ? state.demoStatus.expires_in_seconds
      : Math.max(0, Math.floor((state.demoExpiresAtMs - Date.now()) / TIME_UNITS.MS_PER_SECOND));
  const { remaining_edits: left, max_edits: max } = state.demoStatus;

  demoBadge.textContent = `Demo: ${left}/${max} edits left · ${formatDurationShort(remainingSeconds)}`;
  demoBadge.classList.toggle("is-exhausted", left <= 0 || remainingSeconds <= 0);
  demoBadge.hidden = false;
}

function renderStoreSwitcher() {
  const switcher = getEl("store-switcher");
  const metaPill = getEl("store-meta-pill");
  switcher.textContent = "";

  if (state.stores.length === 0) {
    const emptyOpt = document.createElement("option");
    emptyOpt.value = "";
    emptyOpt.textContent = "No supermarkets";
    switcher.appendChild(emptyOpt);
    switcher.disabled = true;
    metaPill.textContent = "No store";
    return;
  }

  switcher.disabled = false;
  for (const store of state.stores) {
    const option = document.createElement("option");
    option.value = store.supermarket_id;
    option.textContent = `${store.name} (${store.location})`;
    option.selected = store.supermarket_id === state.activeStoreId;
    switcher.appendChild(option);
  }

  const active = getActiveStore();
  metaPill.textContent = active
    ? `${active.width}${RUNTIME_CONFIG.coordinate_unit} × ${active.height}${RUNTIME_CONFIG.coordinate_unit}`
    : "--";
}

function renderStoreSummary() {
  const store = getActiveStore();
  const shelvesEl = getEl("summary-shelves");
  const productsEl = getEl("summary-products");
  const expiredEl = getEl("summary-expired");
  const soonEl = getEl("summary-soon");

  if (!store) {
    shelvesEl.textContent = "Shelves: 0";
    productsEl.textContent = "Products: 0";
    expiredEl.hidden = true;
    soonEl.hidden = true;
    return;
  }

  const shelves = store.shelves || [];
  let totalProducts = 0;
  let expiredCount = 0;
  let soonCount = 0;

  for (const shelf of shelves) {
    for (const product of shelf.products || []) {
      totalProducts += 1;
      const info = getProductExpiryInfo(product.expiration_date);
      if (info.status === EXPIRY_STATUS.EXPIRED) {
        expiredCount += 1;
      } else if (info.status === EXPIRY_STATUS.SOON) {
        soonCount += 1;
      }
    }
  }

  shelvesEl.textContent = `Shelves: ${shelves.length}`;
  productsEl.textContent = `Products: ${totalProducts}`;
  expiredEl.textContent = `Expired: ${expiredCount}`;
  expiredEl.hidden = expiredCount === 0;
  soonEl.textContent = `Expiring soon: ${soonCount}`;
  soonEl.hidden = soonCount === 0;
}

function renderEmptyMapHint() {
  const store = getActiveStore();
  const emptyBox = getEl("map-empty-state");
  const emptyText = getEl("map-empty-text");
  if (!store) {
    emptyText.textContent = "Create a supermarket using 'New Store' to start mapping shelves.";
    emptyBox.hidden = false;
    return;
  }
  if (!store.shelves || store.shelves.length === 0) {
    emptyText.textContent = state.isEditMode
      ? "No shelves yet. Tap '+ Shelf' below to place your first shelf."
      : "No shelves yet. Switch to Edit Mode below to add shelves.";
    emptyBox.hidden = false;
    return;
  }
  emptyBox.hidden = true;
}

function renderModeControls() {
  const modeBtn = getEl("btn-mode-toggle");
  const modeLabel = getEl("mode-toggle-label");
  const addShelfBtn = getEl("btn-add-shelf");
  const snapBtn = getEl("btn-snap-toggle");
  const undoBtn = getEl("btn-undo-layout");

  modeLabel.textContent = state.isEditMode ? "Edit Mode" : "View Mode";
  modeBtn.classList.toggle("is-editing", state.isEditMode);
  addShelfBtn.disabled = state.isActionLocked || !getActiveStore();

  snapBtn.classList.toggle("is-snap-on", state.snapToGrid);
  snapBtn.setAttribute("aria-pressed", state.snapToGrid ? "true" : "false");
  getEl("snap-toggle-label").textContent = state.snapToGrid ? "Snap" : "Free";

  const canUndo =
    state.isEditMode &&
    !state.isActionLocked &&
    Boolean(state.lastLayoutUndo) &&
    state.lastLayoutUndo.supermarketId === state.activeStoreId;
  undoBtn.disabled = !canUndo;
}

function setDrawerTab(tabName) {
  state.activeDrawerTab = tabName === DRAWER_TABS.LAYOUT ? DRAWER_TABS.LAYOUT : DRAWER_TABS.PRODUCTS;
  const isProducts = state.activeDrawerTab === DRAWER_TABS.PRODUCTS;

  getEl("tab-btn-products").classList.toggle("is-active", isProducts);
  getEl("tab-btn-products").setAttribute("aria-selected", isProducts ? "true" : "false");
  getEl("tab-btn-layout").classList.toggle("is-active", !isProducts);
  getEl("tab-btn-layout").setAttribute("aria-selected", !isProducts ? "true" : "false");

  getEl("tab-panel-products").hidden = !isProducts;
  getEl("tab-panel-layout").hidden = isProducts;
}

function computeBoardPosition(clientX, clientY) {
  const board = getEl("shelf-minimap-board");
  const rect = board.getBoundingClientRect();
  const rawX = (clientX - rect.left) / Math.max(1, rect.width);
  const rawY = (clientY - rect.top) / Math.max(1, rect.height);
  return {
    posX: formatPosCoord(
      Math.min(PRODUCT_POS_LIMITS.PIN_CLAMP_MAX, Math.max(PRODUCT_POS_LIMITS.PIN_CLAMP_MIN, rawX))
    ),
    posY: formatPosCoord(
      Math.min(PRODUCT_POS_LIMITS.PIN_CLAMP_MAX, Math.max(PRODUCT_POS_LIMITS.PIN_CLAMP_MIN, rawY))
    ),
  };
}

function renderShelfMinimap(shelf) {
  const pinsEl = getEl("shelf-minimap-pins");
  const statusEl = getEl("minimap-status");
  const swapBtn = getEl("btn-swap-front-back");
  const products = shelf.products || [];

  pinsEl.textContent = "";
  swapBtn.disabled = state.isActionLocked || products.length === 0;

  if (products.length === 0) {
    statusEl.textContent = "No items on this shelf yet. Add one to place it on the map.";
    return;
  }

  const hasSelected = products.some((item) => item.product_id === state.selectedProductId);
  if (!hasSelected) {
    state.selectedProductId = products[0].product_id;
  }

  products.forEach((product, idx) => {
    const posX = formatPosCoord(product.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
    const posY = formatPosCoord(product.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
    const expiryInfo = getProductExpiryInfo(product.expiration_date);
    const pin = document.createElement("button");
    pin.type = "button";
    pin.className = `minimap-pin ${getExpiryCssClass(expiryInfo.status)}`;
    if (product.product_id === state.selectedProductId) {
      pin.classList.add("is-selected");
    }
    pin.style.left = `${posX * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
    pin.style.top = `${posY * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
    pin.textContent = String(idx + 1);
    pin.setAttribute("aria-label", `${product.name} (${getProductSlotLabel(posX, posY)})`);
    pin.title = `${product.name} · ${getProductSlotLabel(posX, posY)}`;
    pin.disabled = state.isActionLocked;

    bindPinPointerDrag(pin, shelf, product);
    pinsEl.appendChild(pin);
  });

  const selected = products.find((item) => item.product_id === state.selectedProductId);
  if (selected) {
    const sx = formatPosCoord(selected.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
    const sy = formatPosCoord(selected.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
    statusEl.textContent = `Selected: ${selected.name} · ${getProductSlotLabel(sx, sy)} (${sx}, ${sy})`;
  }
}

function bindPinPointerDrag(pin, shelf, product) {
  let startClientX = 0;
  let startClientY = 0;
  let hasMoved = false;
  let latestX = formatPosCoord(product.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
  let latestY = formatPosCoord(product.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
  const origX = latestX;
  const origY = latestY;

  pin.addEventListener("pointerdown", (evt) => {
    if (state.isActionLocked) {
      return;
    }
    evt.stopPropagation();
    startClientX = evt.clientX;
    startClientY = evt.clientY;
    hasMoved = false;
    state.selectedProductId = product.product_id;
    pin.setPointerCapture(evt.pointerId);
  });

  pin.addEventListener("pointermove", (evt) => {
    if (!pin.hasPointerCapture(evt.pointerId)) {
      return;
    }
    const dist = Math.hypot(evt.clientX - startClientX, evt.clientY - startClientY);
    if (dist > UI_TIMERS.MINIMAP_DRAG_THRESHOLD_PX) {
      hasMoved = true;
    }
    if (!hasMoved) {
      return;
    }
    const next = computeBoardPosition(evt.clientX, evt.clientY);
    latestX = next.posX;
    latestY = next.posY;
    pin.style.left = `${latestX * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
    pin.style.top = `${latestY * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
    getEl("minimap-status").textContent =
      `Moving: ${product.name} · ${getProductSlotLabel(latestX, latestY)} (${latestX}, ${latestY})`;
  });

  const finishDrag = async (evt) => {
    if (!pin.hasPointerCapture(evt.pointerId)) {
      return;
    }
    pin.releasePointerCapture(evt.pointerId);
    if (!hasMoved) {
      renderShelfProducts(shelf);
      return;
    }
    await commitProductPosition(shelf, product, latestX, latestY, origX, origY);
  };

  pin.addEventListener("pointerup", finishDrag);
  pin.addEventListener("pointercancel", () => {
    pin.style.left = `${origX * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
    pin.style.top = `${origY * PRODUCT_POS_LIMITS.PRECISION_SCALE}%`;
    renderShelfMinimap(shelf);
  });
}

async function commitProductPosition(shelf, product, nextX, nextY, prevX, prevY) {
  const store = getActiveStore();
  if (!store) {
    return;
  }
  await withActionLock(async () => {
    try {
      const updated = await updateProduct(store.supermarket_id, product.product_id, {
        pos_x: nextX,
        pos_y: nextY,
      });
      if (updated.demo_status) {
        updateDemoStatus(updated.demo_status);
      }
      replaceProductInStore(store, updated);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(
        `Moved '${updated.name}' to ${getProductSlotLabel(updated.pos_x, updated.pos_y)}.`,
        ALERT_TYPES.SUCCESS
      );
    } catch (err) {
      product.pos_x = prevX;
      product.pos_y = prevY;
      renderShelfMinimap(shelf);
      showAlert(err.message || "Could not update product position.", ALERT_TYPES.ERROR);
    }
  });
}

function renderFilterPills() {
  getEl("filter-row-all").classList.toggle("is-active", state.productRowFilter === PRODUCT_ROW_FILTERS.ALL);
  getEl("filter-row-front").classList.toggle("is-active", state.productRowFilter === PRODUCT_ROW_FILTERS.FRONT);
  getEl("filter-row-back").classList.toggle("is-active", state.productRowFilter === PRODUCT_ROW_FILTERS.BACK);
}

function renderShelfProducts(shelf) {
  const listEl = getEl("shelf-products-list");
  const emptyEl = getEl("shelf-products-empty");
  const summaryEl = getEl("shelf-products-summary");
  const addBtn = getEl("btn-open-add-product");
  const allProducts = shelf.products || [];

  renderShelfMinimap(shelf);
  renderFilterPills();

  const frontCount = allProducts.filter(
    (item) => (item.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y) >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD
  ).length;
  const backCount = allProducts.length - frontCount;

  const filtered = allProducts.filter((item) => {
    const posY = item.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y;
    if (state.productRowFilter === PRODUCT_ROW_FILTERS.FRONT) {
      return posY >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD;
    }
    if (state.productRowFilter === PRODUCT_ROW_FILTERS.BACK) {
      return posY < PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD;
    }
    return true;
  });

  listEl.textContent = "";
  addBtn.disabled = state.isActionLocked;
  summaryEl.textContent = `${allProducts.length} total (${frontCount} front · ${backCount} back)`;
  emptyEl.hidden = filtered.length > 0;

  for (const product of filtered) {
    const expiryInfo = getProductExpiryInfo(product.expiration_date);
    const posX = formatPosCoord(product.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
    const posY = formatPosCoord(product.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
    const isFront = posY >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD;

    const card = document.createElement("li");
    card.className = "product-card";
    if (product.product_id === state.selectedProductId) {
      card.classList.add("is-selected");
    }

    const topRow = document.createElement("div");
    topRow.className = "product-card-top";
    topRow.addEventListener("click", () => {
      state.selectedProductId = product.product_id;
      renderShelfProducts(shelf);
    });

    const titleWrap = document.createElement("div");
    const nameEl = document.createElement("div");
    nameEl.className = "product-name";
    nameEl.textContent = product.name;

    const metaEl = document.createElement("div");
    metaEl.className = "product-meta";
    metaEl.textContent = `${product.barcode} · Exp: ${formatDate(product.expiration_date)} · ${getProductSlotLabel(posX, posY)}`;

    titleWrap.appendChild(nameEl);
    titleWrap.appendChild(metaEl);

    const pillEl = document.createElement("span");
    pillEl.className = `expiry-pill ${getExpiryCssClass(expiryInfo.status)}`;
    pillEl.textContent = expiryInfo.label;

    topRow.appendChild(titleWrap);
    topRow.appendChild(pillEl);

    const actionsRow = document.createElement("div");
    actionsRow.className = "product-card-actions";

    const flipBtn = document.createElement("button");
    flipBtn.type = "button";
    flipBtn.className = "btn btn-secondary";
    flipBtn.textContent = isFront ? "To Back" : "To Front";
    flipBtn.disabled = state.isActionLocked;
    flipBtn.addEventListener("click", () => {
      const targetY = isFront
        ? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y
        : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y;
      commitProductPosition(shelf, product, posX, targetY, posX, posY);
    });

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-secondary";
    editBtn.textContent = "Edit";
    editBtn.disabled = state.isActionLocked;
    editBtn.addEventListener("click", () => openProductModal(shelf.shelf_number, product));

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn btn-danger";
    deleteBtn.textContent = "Remove";
    deleteBtn.disabled = state.isActionLocked;
    deleteBtn.addEventListener("click", () => requestDeleteProduct(product));

    actionsRow.appendChild(flipBtn);
    actionsRow.appendChild(editBtn);
    actionsRow.appendChild(deleteBtn);

    card.appendChild(topRow);
    card.appendChild(actionsRow);
    listEl.appendChild(card);
  }
}

function renderInspector({ focusDrawer = false } = {}) {
  const panel = getEl("shelf-inspector");
  const shelf = getSelectedShelf();
  if (!shelf) {
    const wasOpen = !panel.hidden;
    panel.hidden = true;
    state.selectedProductId = null;
    if (wasOpen && state.lastFocusedBeforeDrawer && document.contains(state.lastFocusedBeforeDrawer)) {
      state.lastFocusedBeforeDrawer.focus();
      state.lastFocusedBeforeDrawer = null;
    }
    return;
  }

  if (panel.hidden && document.activeElement instanceof HTMLElement) {
    state.lastFocusedBeforeDrawer = document.activeElement;
  }
  panel.hidden = false;
  getEl("inspector-title").textContent = `Shelf #${shelf.shelf_number} — ${shelf.label}`;
  setDrawerTab(state.activeDrawerTab);
  renderShelfProducts(shelf);

  getEl("edit-shelf-label").value = shelf.label;
  getEl("edit-shelf-shape").value = shelf.shape || SHELF_SHAPES.RECTANGLE;
  getEl("edit-shelf-rotation").value = String(shelf.rotation ?? 0);
  getEl("edit-shelf-x").value = String(shelf.x);
  getEl("edit-shelf-y").value = String(shelf.y);
  getEl("edit-shelf-w").value = String(shelf.width);
  getEl("edit-shelf-h").value = String(shelf.height);

  const canEdit = state.isEditMode && !state.isActionLocked;
  for (const id of [
    "edit-shelf-label",
    "edit-shelf-shape",
    "edit-shelf-rotation",
    "edit-shelf-x",
    "edit-shelf-y",
    "edit-shelf-w",
    "edit-shelf-h",
    "btn-rotate-shelf",
    "btn-duplicate-shelf",
    "btn-save-shelf",
    "btn-delete-shelf",
  ]) {
    getEl(id).disabled = !canEdit;
  }
  getEl("inspector-readonly-hint").hidden = state.isEditMode;

  if (focusDrawer) {
    const focusTarget =
      state.activeDrawerTab === DRAWER_TABS.PRODUCTS
        ? getEl("btn-open-add-product")
        : getEl("btn-inspector-close");
    if (focusTarget) {
      focusTarget.focus();
    }
  }
}

function syncSavingIndicator() {
  getEl("map-saving-pill").hidden = state.savingShelvesCount <= 0;
}

function selectShelfOnMap(shelfNumber, { tab = null, focusDrawer = false } = {}) {
  if (tab) {
    state.activeDrawerTab = tab;
  }
  if (state.selectedShelfNumber !== shelfNumber) {
    state.selectedProductId = null;
    clearPendingNudgeTimer();
  }
  state.selectedShelfNumber = shelfNumber;
  if (mapCanvas) {
    mapCanvas.selectShelf(shelfNumber);
  }
  renderInspector({ focusDrawer });
}

function selectActiveStore(storeId) {
  clearSearchState();
  clearPendingNudgeTimer();
  state.activeStoreId = storeId;
  state.selectedShelfNumber = null;
  state.selectedProductId = null;
  clearLayoutUndoIfStale(storeId);
  setSavedStoreId(storeId);
  renderStoreSwitcher();
  renderStoreSummary();
  if (mapCanvas) {
    mapCanvas.setStore(getActiveStore());
    mapCanvas.setEditMode(state.isEditMode);
  }
  renderEmptyMapHint();
  renderModeControls();
  renderInspector();
}

function syncStoreDataToCanvas() {
  const active = getActiveStore();
  if (mapCanvas) {
    mapCanvas.refreshStore(active);
    mapCanvas.setEditMode(state.isEditMode);
    if (state.selectedShelfNumber !== null) {
      mapCanvas.selectShelf(state.selectedShelfNumber);
    }
  }
  renderStoreSwitcher();
  renderStoreSummary();
  renderEmptyMapHint();
  renderModeControls();
  renderInspector();
}

function getVisibleModal() {
  return Array.from(document.querySelectorAll(".modal-backdrop")).find((el) => !el.hidden) || null;
}

function getFocusableElements(container) {
  return Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
    (el) => el instanceof HTMLElement && el.offsetParent !== null
  );
}

function openModal(modalId) {
  const modal = getEl(modalId);
  if (!modal) {
    return;
  }
  if (!getVisibleModal() && document.activeElement instanceof HTMLElement) {
    state.lastFocusedBeforeModal = document.activeElement;
  }
  modal.hidden = false;
  const focusables = getFocusableElements(modal);
  const firstInput = focusables.find((el) => el.tagName === "INPUT" || el.tagName === "SELECT");
  const target = firstInput || focusables[0];
  if (target) {
    target.focus();
  }
}

function closeModal(modalId) {
  const modal = getEl(modalId);
  if (modal) {
    modal.hidden = true;
  }
  if (modalId === "modal-confirm") {
    state.confirmCallback = null;
  }
  if (
    !getVisibleModal() &&
    state.lastFocusedBeforeModal &&
    document.contains(state.lastFocusedBeforeModal)
  ) {
    state.lastFocusedBeforeModal.focus();
    state.lastFocusedBeforeModal = null;
  }
}

function closeAllModals() {
  state.confirmCallback = null;
  document.querySelectorAll(".modal-backdrop").forEach((modal) => {
    modal.hidden = true;
  });
  if (state.lastFocusedBeforeModal && document.contains(state.lastFocusedBeforeModal)) {
    state.lastFocusedBeforeModal.focus();
    state.lastFocusedBeforeModal = null;
  }
}

function handleModalFocusTrap(evt) {
  if (evt.key !== "Tab") {
    return;
  }
  const activeModal = getVisibleModal();
  if (!activeModal) {
    return;
  }
  const focusables = getFocusableElements(activeModal);
  if (focusables.length === 0) {
    evt.preventDefault();
    return;
  }
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  if (evt.shiftKey && (document.activeElement === first || !activeModal.contains(document.activeElement))) {
    evt.preventDefault();
    last.focus();
  } else if (!evt.shiftKey && document.activeElement === last) {
    evt.preventDefault();
    first.focus();
  }
}

function showDemoLimitModal({ title, message }) {
  getEl("demo-limit-title").textContent = title;
  getEl("demo-limit-body").textContent = message;
  openModal("modal-demo-limit");
}

function openConfirmModal({ title, message, onConfirm }) {
  getEl("confirm-title").textContent = title;
  getEl("confirm-body").textContent = message;
  state.confirmCallback = onConfirm;
  openModal("modal-confirm");
}

function getActionLockButtons() {
  return [
    getEl("store-switcher"),
    getEl("btn-new-store"),
    getEl("btn-auth-action"),
    getEl("btn-add-shelf"),
    getEl("btn-undo-layout"),
    getEl("btn-submit-store"),
    getEl("btn-submit-shelf"),
    getEl("btn-submit-product"),
    getEl("btn-submit-login"),
    getEl("btn-rotate-shelf"),
    getEl("btn-duplicate-shelf"),
    getEl("btn-save-shelf"),
    getEl("btn-delete-shelf"),
    getEl("btn-open-add-product"),
    getEl("btn-swap-front-back"),
    getEl("btn-demo-restart"),
    getEl("btn-confirm-accept"),
  ];
}

async function withActionLock(task) {
  if (state.isActionLocked) {
    return null;
  }
  state.isActionLocked = true;
  setLoading(true, getActionLockButtons());
  try {
    return await task();
  } finally {
    state.isActionLocked = false;
    setLoading(false, getActionLockButtons());
    renderStoreSwitcher();
    renderModeControls();
    renderInspector();
  }
}

async function loadStoresAndRender() {
  const payload = await listStores();
  state.stores = payload.stores || [];
  if (payload.demo_status) {
    updateDemoStatus(payload.demo_status);
  }
  const savedId = getSavedStoreId();
  const hasSaved = state.stores.some((store) => store.supermarket_id === savedId);
  const nextId = hasSaved
    ? savedId
    : state.stores.length > 0
      ? state.stores[0].supermarket_id
      : null;
  selectActiveStore(nextId);
}

async function ensureDemoSession() {
  state.user = null;
  const existingId = getDemoSessionId();
  if (existingId) {
    try {
      await loadStoresAndRender();
      return;
    } catch (err) {
      if (err.code !== ERROR_CODES.DEMO_EXPIRED && err.status !== HTTP_STATUS.GONE) {
        throw err;
      }
      setDemoSessionId(null);
    }
  }
  const created = await createDemoSession();
  setDemoSessionId(created.session_id);
  updateDemoStatus(created.demo_status);
  await loadStoresAndRender();
}

async function initializeSession() {
  const token = getAuthToken();
  if (token) {
    try {
      const user = await fetchCurrentUser();
      state.user = user;
      state.demoStatus = null;
      renderTopBarStatus();
      await loadStoresAndRender();
      return;
    } catch {
      setAuthToken(null);
    }
  }
  await ensureDemoSession();
}

function applyInputConstraintsFromConfig() {
  const storeLimits = RUNTIME_CONFIG.store_limits;
  const shelfLimits = RUNTIME_CONFIG.shelf_limits;
  const barcodeLimits = RUNTIME_CONFIG.barcode_limits;
  const step = String(RUNTIME_CONFIG.grid_snap_step_m);

  getEl("new-store-width").min = String(storeLimits.min_width_m);
  getEl("new-store-width").max = String(storeLimits.max_width_m);
  getEl("new-store-width").step = step;
  getEl("new-store-height").min = String(storeLimits.min_height_m);
  getEl("new-store-height").max = String(storeLimits.max_height_m);
  getEl("new-store-height").step = step;

  getEl("add-shelf-number").min = String(shelfLimits.min_number);
  getEl("add-shelf-number").max = String(shelfLimits.max_number);

  for (const id of ["add-shelf-x", "add-shelf-y", "edit-shelf-x", "edit-shelf-y"]) {
    getEl(id).step = step;
  }
  for (const id of ["add-shelf-w", "edit-shelf-w"]) {
    getEl(id).min = String(shelfLimits.min_width_m);
    getEl(id).max = String(shelfLimits.max_width_m);
    getEl(id).step = step;
  }
  for (const id of ["add-shelf-h", "edit-shelf-h"]) {
    getEl(id).min = String(shelfLimits.min_height_m);
    getEl(id).max = String(shelfLimits.max_height_m);
    getEl(id).step = step;
  }

  getEl("new-store-name").maxLength = TEXT_LIMITS.MAX_NAME;
  getEl("new-store-location").maxLength = TEXT_LIMITS.MAX_LOCATION;
  getEl("add-shelf-label").maxLength = TEXT_LIMITS.MAX_LABEL;
  getEl("edit-shelf-label").maxLength = TEXT_LIMITS.MAX_LABEL;
  getEl("login-username").minLength = TEXT_LIMITS.MIN_USERNAME;
  getEl("login-username").maxLength = TEXT_LIMITS.MAX_USERNAME;
  getEl("login-password").minLength = TEXT_LIMITS.MIN_PASSWORD;
  getEl("login-password").maxLength = TEXT_LIMITS.MAX_PASSWORD_BYTES;
  getEl("product-name").maxLength = TEXT_LIMITS.MAX_NAME;
  getEl("product-barcode").minLength = barcodeLimits.min_length;
  getEl("product-barcode").maxLength = barcodeLimits.max_length;
  getEl("product-search-input").maxLength = TEXT_LIMITS.MAX_NAME;
}

function populateProductShelfOptions(store, selectedShelfNumber) {
  const select = getEl("product-shelf-select");
  select.textContent = "";
  for (const shelf of store?.shelves || []) {
    const option = document.createElement("option");
    option.value = String(shelf.shelf_number);
    option.textContent = `#${shelf.shelf_number} ${shelf.label}`;
    option.selected = shelf.shelf_number === selectedShelfNumber;
    select.appendChild(option);
  }
}

function setModalProductPosition(posX, posY) {
  const safeX = formatPosCoord(posX);
  const safeY = formatPosCoord(posY);
  getEl("product-pos-x").value = String(safeX);
  getEl("product-pos-y").value = String(safeY);
  getEl("product-pos-readout").textContent = `${getProductSlotLabel(safeX, safeY)} (${safeX}, ${safeY})`;

  document.querySelectorAll(".pos-slot-btn").forEach((btn) => {
    const bx = Number(btn.getAttribute("data-pos-x"));
    const by = Number(btn.getAttribute("data-pos-y"));
    const sameRow =
      (by >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD) ===
      (safeY >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD);
    const closeX = Math.abs(bx - safeX) < 0.16;
    btn.classList.toggle("is-active", sameRow && closeX);
  });
}

function openProductModal(defaultShelfNumber, product = null) {
  const store = getActiveStore();
  if (!store || !store.shelves || store.shelves.length === 0) {
    showAlert("Add a shelf before adding products.", ALERT_TYPES.WARNING);
    return;
  }

  state.editingProductId = product ? product.product_id : null;
  getEl("product-modal-title").textContent = product ? "Edit Product" : "Add Product";
  getEl("btn-submit-product").textContent = product ? "Save Changes" : "Add Product";

  getEl("product-name").value = product ? product.name : "";
  getEl("product-barcode").value = product ? product.barcode : "";
  getEl("product-expiry").value = product ? formatDate(product.expiration_date) : formatDate(new Date());
  populateProductShelfOptions(store, product ? product.shelf_number : defaultShelfNumber);
  setModalProductPosition(
    product ? (product.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X) : PRODUCT_POS_LIMITS.SLOT_CENTER_X,
    product ? (product.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y) : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y
  );

  openModal("modal-product");
}

async function handleProductSubmit(evt) {
  evt.preventDefault();
  const store = getActiveStore();
  if (!store) {
    return;
  }

  const name = getEl("product-name").value;
  const barcode = getEl("product-barcode").value;
  const expirationDate = getEl("product-expiry").value;
  const shelfNumber = Number(getEl("product-shelf-select").value);
  const posX = formatPosCoord(getEl("product-pos-x").value);
  const posY = formatPosCoord(getEl("product-pos-y").value);

  const validationError = validateProductForm({
    name,
    barcode,
    expirationDate,
    shelfNumber,
    posX,
    posY,
  });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  const payload = {
    name: name.trim(),
    barcode: barcode.trim(),
    expiration_date: formatDate(expirationDate),
    shelf_number: shelfNumber,
    pos_x: posX,
    pos_y: posY,
  };

  await withActionLock(async () => {
    try {
      if (state.editingProductId) {
        const updated = await updateProduct(store.supermarket_id, state.editingProductId, payload);
        if (updated.demo_status) {
          updateDemoStatus(updated.demo_status);
        }
        replaceProductInStore(store, updated);
        state.selectedShelfNumber = updated.shelf_number;
        state.selectedProductId = updated.product_id;
        closeModal("modal-product");
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(`Updated '${updated.name}'.`, ALERT_TYPES.SUCCESS);
      } else {
        const created = await addProduct(store.supermarket_id, payload);
        if (created.demo_status) {
          updateDemoStatus(created.demo_status);
        }
        addProductToLocalStore(store, created);
        state.selectedShelfNumber = created.shelf_number;
        state.selectedProductId = created.product_id;
        closeModal("modal-product");
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(`Added '${created.name}' to Shelf #${created.shelf_number}.`, ALERT_TYPES.SUCCESS);
      }
    } catch (err) {
      showAlert(err.message || "Could not save product.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleSwapFrontBack() {
  const store = getActiveStore();
  const shelf = getSelectedShelf();
  if (!store || !shelf || !(shelf.products || []).length) {
    return;
  }

  const products = shelf.products;
  const selected = products.find((item) => item.product_id === state.selectedProductId);
  if (selected) {
    const curX = formatPosCoord(selected.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
    const curY = formatPosCoord(selected.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
    const nextY =
      curY >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD
        ? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y
        : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y;
    await commitProductPosition(shelf, selected, curX, nextY, curX, curY);
    return;
  }

  const backItems = products
    .filter((p) => (p.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y) < PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD)
    .sort((a, b) => a.expiration_date.localeCompare(b.expiration_date));
  const frontItems = products
    .filter((p) => (p.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y) >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD)
    .sort((a, b) => b.expiration_date.localeCompare(a.expiration_date));

  if (backItems.length > 0 && frontItems.length > 0) {
    const oldestBack = backItems[0];
    const newestFront = frontItems[0];
    const backY = formatPosCoord(oldestBack.pos_y ?? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y);
    const frontY = formatPosCoord(newestFront.pos_y ?? PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y);
    await withActionLock(async () => {
      try {
        const resA = await updateProduct(store.supermarket_id, oldestBack.product_id, {
          pos_y: frontY,
        });
        const resB = await updateProduct(store.supermarket_id, newestFront.product_id, {
          pos_y: backY,
        });
        if (resB.demo_status || resA.demo_status) {
          updateDemoStatus(resB.demo_status || resA.demo_status);
        }
        replaceProductInStore(store, resA);
        replaceProductInStore(store, resB);
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(
          `Rotated '${resA.name}' to Front and '${resB.name}' to Back.`,
          ALERT_TYPES.SUCCESS
        );
      } catch (err) {
        showAlert(err.message || "Could not swap front and back items.", ALERT_TYPES.ERROR);
      }
    });
    return;
  }

  const fallback = backItems[0] || frontItems[0];
  const fy = formatPosCoord(fallback.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
  const fx = formatPosCoord(fallback.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
  const targetY =
    fy >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD
      ? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y
      : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y;
  await commitProductPosition(shelf, fallback, fx, targetY, fx, fy);
}

function removeProductFromLocalStore(store, productId) {
  for (const shelf of store.shelves || []) {
    shelf.products = (shelf.products || []).filter((item) => item.product_id !== productId);
  }
}

function addProductToLocalStore(store, product) {
  const targetShelf = (store.shelves || []).find(
    (shelf) => shelf.shelf_number === product.shelf_number
  );
  if (targetShelf) {
    targetShelf.products = [...(targetShelf.products || []), product];
  }
}

function replaceProductInStore(store, updatedProduct) {
  removeProductFromLocalStore(store, updatedProduct.product_id);
  addProductToLocalStore(store, updatedProduct);
}

function requestDeleteProduct(product) {
  const store = getActiveStore();
  if (!store) {
    return;
  }
  openConfirmModal({
    title: "Remove Product?",
    message: `Remove '${product.name}' (${product.barcode}) from Shelf #${product.shelf_number}?`,
    onConfirm: async () => {
      await withActionLock(async () => {
        try {
          const result = await deleteProduct(store.supermarket_id, product.product_id);
          if (result && result.demo_status) {
            updateDemoStatus(result.demo_status);
          }
          removeProductFromLocalStore(store, product.product_id);
          if (state.selectedProductId === product.product_id) {
            state.selectedProductId = null;
          }
          syncStoreDataToCanvas();
          triggerHaptic();
          showAlert(`Removed '${product.name}'.`, ALERT_TYPES.SUCCESS);
        } catch (err) {
          showAlert(err.message || "Could not remove product.", ALERT_TYPES.ERROR);
        }
      });
    },
  });
}

function clearSearchState() {
  if (searchDebounceTimer !== null) {
    window.clearTimeout(searchDebounceTimer);
    searchDebounceTimer = null;
  }
  if (searchAbortController) {
    searchAbortController.abort();
    searchAbortController = null;
  }
  const input = getEl("product-search-input");
  if (input) {
    input.value = "";
  }
  getEl("btn-search-clear").hidden = true;
  getEl("search-loading-pill").hidden = true;
  getEl("search-results-panel").hidden = true;
  getEl("search-results-panel").textContent = "";
  if (mapCanvas) {
    mapCanvas.setHighlightedShelves([]);
  }
}

function renderSearchResults(products, query) {
  const panel = getEl("search-results-panel");
  panel.textContent = "";

  if (!query) {
    panel.hidden = true;
    return;
  }
  if (products.length === 0) {
    const emptyMsg = document.createElement("div");
    emptyMsg.className = "hint-text";
    emptyMsg.textContent = `No products matching '${query}'.`;
    panel.appendChild(emptyMsg);
    panel.hidden = false;
    return;
  }

  for (const product of products) {
    const info = getProductExpiryInfo(product.expiration_date);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "search-result-item";

    const left = document.createElement("div");
    const title = document.createElement("div");
    title.className = "search-result-title";
    title.textContent = product.name;

    const meta = document.createElement("div");
    meta.className = "search-result-meta";
    meta.textContent = `Shelf #${product.shelf_number} · ${product.barcode}`;
    left.appendChild(title);
    left.appendChild(meta);

    const badge = document.createElement("span");
    badge.className = `expiry-pill ${getExpiryCssClass(info.status)}`;
    badge.textContent = info.label;

    btn.appendChild(left);
    btn.appendChild(badge);
    btn.addEventListener("click", () => {
      triggerHaptic();
      panel.hidden = true;
      state.selectedProductId = product.product_id;
      selectShelfOnMap(product.shelf_number, { tab: DRAWER_TABS.PRODUCTS, focusDrawer: true });
    });

    panel.appendChild(btn);
  }
  panel.hidden = false;
}

function handleSearchInput(rawQuery) {
  const trimmed = rawQuery.trim();
  getEl("btn-search-clear").hidden = rawQuery.length === 0;

  if (searchDebounceTimer !== null) {
    window.clearTimeout(searchDebounceTimer);
    searchDebounceTimer = null;
  }
  if (searchAbortController) {
    searchAbortController.abort();
    searchAbortController = null;
  }

  const store = getActiveStore();
  if (!trimmed || !store) {
    getEl("search-loading-pill").hidden = true;
    getEl("search-results-panel").hidden = true;
    if (mapCanvas) {
      mapCanvas.setHighlightedShelves([]);
    }
    return;
  }

  searchDebounceTimer = window.setTimeout(async () => {
    const controller = new AbortController();
    searchAbortController = controller;
    getEl("search-loading-pill").hidden = false;

    try {
      const response = await searchProducts(store.supermarket_id, trimmed, {
        signal: controller.signal,
      });
      if (controller.signal.aborted) {
        return;
      }
      if (response.demo_status) {
        updateDemoStatus(response.demo_status);
      }
      const matchedProducts = response.products || [];
      const shelfNumbers = matchedProducts.map((item) => item.shelf_number);
      if (mapCanvas) {
        mapCanvas.setHighlightedShelves(shelfNumbers);
      }
      renderSearchResults(matchedProducts, trimmed);
    } catch (err) {
      if (err && err.name === "AbortError") {
        return;
      }
      showAlert(err.message || "Search failed.", ALERT_TYPES.ERROR);
    } finally {
      if (searchAbortController === controller) {
        getEl("search-loading-pill").hidden = true;
        searchAbortController = null;
      }
    }
  }, UI_TIMERS.SEARCH_DEBOUNCE_MS);
}

async function handleShelfCommitRect(shelfNumber, nextRect, prevRect) {
  const store = getActiveStore();
  if (!store) {
    return;
  }
  const shelf = (store.shelves || []).find((item) => item.shelf_number === shelfNumber);
  if (!shelf) {
    return;
  }

  const localError = validateShelfInStore({
    store,
    shelfNumber,
    rect: nextRect,
  });
  if (localError) {
    showAlert(localError, ALERT_TYPES.WARNING);
    syncStoreDataToCanvas();
    return;
  }

  const prevSnapshot = {
    ...captureShelfSnapshot(shelf),
    ...prevRect,
  };
  Object.assign(shelf, nextRect);
  renderInspector();
  state.savingShelvesCount += 1;
  syncSavingIndicator();
  if (mapCanvas) {
    mapCanvas.setShelfSaving(shelfNumber, true);
  }

  try {
    const updated = await updateShelf(store.supermarket_id, shelfNumber, { rect: nextRect });
    Object.assign(shelf, {
      label: updated.label,
      x: updated.x,
      y: updated.y,
      width: updated.width,
      height: updated.height,
      shape: updated.shape,
      rotation: updated.rotation,
    });
    if (updated.demo_status) {
      updateDemoStatus(updated.demo_status);
    }
    recordLayoutUndo(store.supermarket_id, shelfNumber, prevSnapshot);
    triggerHaptic();
    showAlert(`Saved Shelf #${shelfNumber}.`, ALERT_TYPES.SUCCESS);
  } catch (err) {
    // Revert locally stored geometry when server rejects update.
    Object.assign(shelf, prevRect);
    showAlert(err.message || "Failed to save shelf position.", ALERT_TYPES.ERROR);
  } finally {
    state.savingShelvesCount = Math.max(0, state.savingShelvesCount - 1);
    syncSavingIndicator();
    if (mapCanvas) {
      mapCanvas.setShelfSaving(shelfNumber, false);
    }
    syncStoreDataToCanvas();
  }
}

function parseSnappedInput(rawValue) {
  if (typeof rawValue !== "string" || !rawValue.trim()) {
    return rawValue;
  }
  const num = Number(rawValue);
  if (!Number.isFinite(num)) {
    return rawValue;
  }
  const step = state.snapToGrid ? RUNTIME_CONFIG.grid_snap_step_m : CANVAS_CONFIG.FINE_SNAP_STEP_M;
  return snapToGrid(num, step);
}

async function handleCreateStoreSubmit(evt) {
  evt.preventDefault();
  const name = getEl("new-store-name").value;
  const location = getEl("new-store-location").value;
  const width = parseSnappedInput(getEl("new-store-width").value);
  const height = parseSnappedInput(getEl("new-store-height").value);

  const validationError = validateStoreForm({ name, location, width, height });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const created = await createStore({
        name: name.trim(),
        location: location.trim(),
        size: { width, height },
      });
      if (created.demo_status) {
        updateDemoStatus(created.demo_status);
      }
      state.stores.push(created);
      closeModal("modal-new-store");
      getEl("form-new-store").reset();
      selectActiveStore(created.supermarket_id);
      triggerHaptic();
      showAlert(`Created '${created.name}'.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not create supermarket.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleAddShelfSubmit(evt) {
  evt.preventDefault();
  const store = getActiveStore();
  const shelfNumber = getEl("add-shelf-number").value;
  const label = getEl("add-shelf-label").value;
  const shape = getEl("add-shelf-shape").value;
  const rotation = Number(getEl("add-shelf-rotation").value);
  const x = parseSnappedInput(getEl("add-shelf-x").value);
  const y = parseSnappedInput(getEl("add-shelf-y").value);
  const width = parseSnappedInput(getEl("add-shelf-w").value);
  const height = parseSnappedInput(getEl("add-shelf-h").value);

  const validationError = validateShelfForm({
    shelfNumber,
    label,
    x,
    y,
    width,
    height,
    shape,
    rotation,
    store,
  });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const created = await addShelf(store.supermarket_id, {
        shelf_number: Number(shelfNumber),
        label: label.trim(),
        rect: { x, y, width, height },
        shape,
        rotation,
      });
      if (created.demo_status) {
        updateDemoStatus(created.demo_status);
      }
      store.shelves = [...(store.shelves || []), created];
      state.selectedShelfNumber = created.shelf_number;
      state.activeDrawerTab = DRAWER_TABS.LAYOUT;
      closeModal("modal-add-shelf");
      getEl("form-add-shelf").reset();
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Added Shelf #${created.shelf_number}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not add shelf.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleSaveInspectorSubmit(evt) {
  evt.preventDefault();
  if (!state.isEditMode) {
    showAlert("Switch to Edit Mode to modify shelves.", ALERT_TYPES.WARNING);
    return;
  }
  const store = getActiveStore();
  const shelf = getSelectedShelf();
  if (!store || !shelf) {
    return;
  }

  const label = getEl("edit-shelf-label").value;
  const shape = getEl("edit-shelf-shape").value;
  const rotation = Number(getEl("edit-shelf-rotation").value);
  const x = parseSnappedInput(getEl("edit-shelf-x").value);
  const y = parseSnappedInput(getEl("edit-shelf-y").value);
  const width = parseSnappedInput(getEl("edit-shelf-w").value);
  const height = parseSnappedInput(getEl("edit-shelf-h").value);

  const validationError = validateShelfForm({
    shelfNumber: shelf.shelf_number,
    label,
    x,
    y,
    width,
    height,
    shape,
    rotation,
    store,
  });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  const prevSnapshot = captureShelfSnapshot(shelf);
  await withActionLock(async () => {
    try {
      const updated = await updateShelf(store.supermarket_id, shelf.shelf_number, {
        label: label.trim(),
        rect: { x, y, width, height },
        shape,
        rotation,
      });
      Object.assign(shelf, {
        label: updated.label,
        x: updated.x,
        y: updated.y,
        width: updated.width,
        height: updated.height,
        shape: updated.shape,
        rotation: updated.rotation,
      });
      if (updated.demo_status) {
        updateDemoStatus(updated.demo_status);
      }
      recordLayoutUndo(store.supermarket_id, shelf.shelf_number, prevSnapshot);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Updated Shelf #${shelf.shelf_number}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not update shelf.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleRotateShelfClick() {
  if (!state.isEditMode) {
    showAlert("Switch to Edit Mode to rotate shelves.", ALERT_TYPES.WARNING);
    return;
  }
  const store = getActiveStore();
  const shelf = getSelectedShelf();
  if (!store || !shelf) {
    return;
  }

  const prevSnapshot = captureShelfSnapshot(shelf);
  const nextRotation = ((shelf.rotation ?? 0) + ROTATION_CONFIG.STEP_DEG) % ROTATION_CONFIG.FULL_DEG;

  await withActionLock(async () => {
    try {
      const updated = await updateShelf(store.supermarket_id, shelf.shelf_number, {
        rotation: nextRotation,
      });
      Object.assign(shelf, {
        rotation: updated.rotation,
      });
      if (updated.demo_status) {
        updateDemoStatus(updated.demo_status);
      }
      recordLayoutUndo(store.supermarket_id, shelf.shelf_number, prevSnapshot);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Rotated Shelf #${shelf.shelf_number} to ${updated.rotation}°.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not rotate shelf.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleDuplicateShelfClick() {
  if (!state.isEditMode) {
    showAlert("Switch to Edit Mode to duplicate shelves.", ALERT_TYPES.WARNING);
    return;
  }
  const store = getActiveStore();
  const shelf = getSelectedShelf();
  if (!store || !shelf) {
    return;
  }

  const nextNum = suggestNextShelfNumber(store);
  const nextLabel = `${shelf.label} (Copy)`.slice(0, TEXT_LIMITS.MAX_LABEL);
  const step = state.snapToGrid ? RUNTIME_CONFIG.grid_snap_step_m : CANVAS_CONFIG.FINE_SNAP_STEP_M;
  const freeRect = findNearestFreeShelfRect(store, shelf, step);

  if (!freeRect) {
    getEl("add-shelf-number").value = String(nextNum);
    getEl("add-shelf-label").value = nextLabel;
    getEl("add-shelf-shape").value = shelf.shape || SHELF_SHAPES.RECTANGLE;
    getEl("add-shelf-rotation").value = String(shelf.rotation ?? 0);
    getEl("add-shelf-w").value = String(shelf.width);
    getEl("add-shelf-h").value = String(shelf.height);
    openModal("modal-add-shelf");
    showAlert("Floor is tight around this shelf. Choose coordinates to place the copy.", ALERT_TYPES.INFO);
    return;
  }

  await withActionLock(async () => {
    try {
      const created = await addShelf(store.supermarket_id, {
        shelf_number: nextNum,
        label: nextLabel,
        rect: freeRect,
        shape: shelf.shape || SHELF_SHAPES.RECTANGLE,
        rotation: shelf.rotation ?? 0,
      });
      if (created.demo_status) {
        updateDemoStatus(created.demo_status);
      }
      store.shelves = [...(store.shelves || []), created];
      state.selectedShelfNumber = created.shelf_number;
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Duplicated as Shelf #${created.shelf_number}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not duplicate shelf.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleUndoLayout() {
  const undo = state.lastLayoutUndo;
  const store = getActiveStore();
  if (!state.isEditMode || !undo || !store || undo.supermarketId !== store.supermarket_id) {
    return;
  }
  const shelf = (store.shelves || []).find((item) => item.shelf_number === undo.shelfNumber);
  if (!shelf) {
    clearLayoutUndoIfStale();
    return;
  }

  const prev = undo.previous;
  await withActionLock(async () => {
    try {
      const updated = await updateShelf(store.supermarket_id, shelf.shelf_number, {
        label: prev.label,
        rect: { x: prev.x, y: prev.y, width: prev.width, height: prev.height },
        shape: prev.shape,
        rotation: prev.rotation,
      });
      Object.assign(shelf, {
        label: updated.label,
        x: updated.x,
        y: updated.y,
        width: updated.width,
        height: updated.height,
        shape: updated.shape,
        rotation: updated.rotation,
      });
      if (updated.demo_status) {
        updateDemoStatus(updated.demo_status);
      }
      state.lastLayoutUndo = null;
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Reverted Shelf #${shelf.shelf_number} layout change.`, ALERT_TYPES.INFO);
    } catch (err) {
      showAlert(err.message || "Could not undo shelf move.", ALERT_TYPES.ERROR);
    }
  });
}

function handleNudgeKey(evt) {
  if (!state.isEditMode || state.isActionLocked || state.selectedShelfNumber === null) {
    return false;
  }
  const step = evt.shiftKey ? CANVAS_CONFIG.NUDGE_FINE_STEP_M : RUNTIME_CONFIG.grid_snap_step_m;
  let dx = 0;
  let dy = 0;
  if (evt.key === "ArrowLeft") {
    dx = -step;
  } else if (evt.key === "ArrowRight") {
    dx = step;
  } else if (evt.key === "ArrowUp") {
    dy = -step;
  } else if (evt.key === "ArrowDown") {
    dy = step;
  } else {
    return false;
  }

  evt.preventDefault();
  const store = getActiveStore();
  const shelf = getSelectedShelf();
  if (!store || !shelf) {
    return true;
  }

  if (!nudgeOriginSnapshot) {
    nudgeOriginSnapshot = captureShelfSnapshot(shelf);
  }

  const nextRect = {
    x: snapToGrid(shelf.x + dx, step),
    y: snapToGrid(shelf.y + dy, step),
    width: shelf.width,
    height: shelf.height,
  };
  const err = validateShelfInStore({
    store,
    shelfNumber: shelf.shelf_number,
    rect: nextRect,
  });
  if (err) {
    renderDragHud({ shelfNumber: shelf.shelf_number, rect: nextRect, isValid: false, error: err });
    showAlert(err, ALERT_TYPES.WARNING);
    return true;
  }

  Object.assign(shelf, nextRect);
  renderDragHud({ shelfNumber: shelf.shelf_number, rect: nextRect, isValid: true });
  syncStoreDataToCanvas();

  if (nudgeCommitTimer !== null) {
    window.clearTimeout(nudgeCommitTimer);
  }
  const targetStoreId = store.supermarket_id;
  const targetShelfNumber = shelf.shelf_number;
  nudgeCommitTimer = window.setTimeout(async () => {
    const origin = nudgeOriginSnapshot;
    nudgeCommitTimer = null;
    nudgeOriginSnapshot = null;
    renderDragHud(null);
    if (!origin) {
      return;
    }
    try {
      const updated = await updateShelf(targetStoreId, targetShelfNumber, {
        rect: {
          x: shelf.x,
          y: shelf.y,
          width: shelf.width,
          height: shelf.height,
        },
      });
      if (updated.demo_status) {
        updateDemoStatus(updated.demo_status);
      }
      recordLayoutUndo(targetStoreId, targetShelfNumber, origin);
      triggerHaptic();
    } catch (saveErr) {
      Object.assign(shelf, { x: origin.x, y: origin.y, width: origin.width, height: origin.height });
      syncStoreDataToCanvas();
      showAlert(saveErr.message || "Could not save nudged shelf position.", ALERT_TYPES.ERROR);
    }
  }, UI_TIMERS.NUDGE_COMMIT_DEBOUNCE_MS);
  return true;
}

async function executeShelfDelete(store, shelfNumber, force) {
  await withActionLock(async () => {
    try {
      const result = await deleteShelf(store.supermarket_id, shelfNumber, force);
      if (result && result.demo_status) {
        updateDemoStatus(result.demo_status);
      }
      store.shelves = (store.shelves || []).filter((item) => item.shelf_number !== shelfNumber);
      state.selectedShelfNumber = null;
      state.selectedProductId = null;
      clearLayoutUndoIfStale(store.supermarket_id, shelfNumber);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Deleted Shelf #${shelfNumber}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      if (!force && err.status === HTTP_STATUS.CONFLICT && err.code === ERROR_CODES.CONFLICT) {
        openConfirmModal({
          title: `Delete Non-Empty Shelf #${shelfNumber}?`,
          message:
            "Remove products before deleting this shelf, or confirm to delete the shelf and all its products.",
          onConfirm: () => executeShelfDelete(store, shelfNumber, true),
        });
        return;
      }
      showAlert(err.message || "Could not delete shelf.", ALERT_TYPES.ERROR);
    }
  });
}

function handleDeleteShelfClick() {
  if (!state.isEditMode) {
    showAlert("Switch to Edit Mode to delete shelves.", ALERT_TYPES.WARNING);
    return;
  }
  const store = getActiveStore();
  const shelf = getSelectedShelf();
  if (!store || !shelf) {
    return;
  }
  if ((shelf.products || []).length > 0) {
    openConfirmModal({
      title: `Delete Non-Empty Shelf #${shelf.shelf_number}?`,
      message:
        "Remove products before deleting this shelf, or confirm to delete the shelf and all its products.",
      onConfirm: () => executeShelfDelete(store, shelf.shelf_number, true),
    });
    return;
  }
  openConfirmModal({
    title: `Delete Shelf #${shelf.shelf_number}?`,
    message: `Are you sure you want to delete '${shelf.label}'?`,
    onConfirm: () => executeShelfDelete(store, shelf.shelf_number, false),
  });
}

async function handleLoginSubmit(evt) {
  evt.preventDefault();
  const username = getEl("login-username").value;
  const password = getEl("login-password").value;
  const validationError = validateLoginForm({ username, password });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const result = await loginManager(username.trim(), password);
      const oldDemoId = getDemoSessionId();
      setAuthToken(result.access_token);
      setDemoSessionId(null);
      state.user = result.user;
      state.demoStatus = null;
      if (oldDemoId) {
        deleteDemoSession().catch(() => {});
      }
      closeAllModals();
      getEl("form-login").reset();
      renderTopBarStatus();
      await loadStoresAndRender();
      triggerHaptic();
      showAlert(`Signed in as ${result.user.username}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Sign in failed.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleRestartDemo() {
  await withActionLock(async () => {
    try {
      setDemoSessionId(null);
      const created = await createDemoSession();
      setDemoSessionId(created.session_id);
      state.user = null;
      updateDemoStatus(created.demo_status);
      closeAllModals();
      await loadStoresAndRender();
      triggerHaptic();
      showAlert("Started a fresh demo session.", ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Unable to restart demo.", ALERT_TYPES.ERROR);
    }
  });
}

function toggleEditMode() {
  state.isEditMode = !state.isEditMode;
  if (mapCanvas) {
    mapCanvas.setEditMode(state.isEditMode);
  }
  triggerHaptic();
  renderModeControls();
  renderEmptyMapHint();
  renderInspector();
  showAlert(
    state.isEditMode
      ? "Edit Mode enabled. Drag, resize, rotate, or nudge shelves."
      : "View Mode enabled. Shelves are locked against accidental drags.",
    ALERT_TYPES.INFO
  );
}

function toggleSnapMode() {
  state.snapToGrid = !state.snapToGrid;
  if (mapCanvas) {
    mapCanvas.setSnapToGrid(state.snapToGrid);
  }
  triggerHaptic();
  renderModeControls();
  showAlert(
    state.snapToGrid
      ? `Grid snap enabled (${RUNTIME_CONFIG.grid_snap_step_m}m steps).`
      : "Free placement enabled with edge alignment guides.",
    ALERT_TYPES.INFO
  );
}

function suggestNextShelfNumber(store) {
  const minNum = RUNTIME_CONFIG.shelf_limits.min_number;
  if (!store || !store.shelves || store.shelves.length === 0) {
    return minNum;
  }
  const maxNum = store.shelves.reduce((acc, item) => Math.max(acc, item.shelf_number), 0);
  return Math.min(RUNTIME_CONFIG.shelf_limits.max_number, maxNum + 1);
}

function bindTopBarEvents() {
  getEl("btn-alert-close").addEventListener("click", hideAlert);
  getEl("btn-theme-toggle").addEventListener("click", () => {
    const nextTheme = state.theme === THEME_MODES.DARK ? THEME_MODES.LIGHT : THEME_MODES.DARK;
    triggerHaptic();
    applyTheme(nextTheme, { persist: true });
  });
  getEl("store-switcher").addEventListener("change", (evt) => {
    selectActiveStore(evt.target.value || null);
  });
  getEl("btn-new-store").addEventListener("click", () => {
    openModal("modal-new-store");
  });
  getEl("btn-auth-action").addEventListener("click", async () => {
    if (state.user) {
      setAuthToken(null);
      state.user = null;
      renderTopBarStatus();
      await withActionLock(async () => {
        try {
          await ensureDemoSession();
          showAlert("Signed out. Returned to demo mode.", ALERT_TYPES.INFO);
        } catch (err) {
          showAlert(err.message || "Could not start demo session.", ALERT_TYPES.ERROR);
        }
      });
      return;
    }
    openModal("modal-login");
  });
  getEl("demo-badge").addEventListener("click", () => {
    if (!state.demoStatus) {
      return;
    }
    const maxEdits = state.demoStatus.max_edits || RUNTIME_CONFIG.demo_limits.max_edits;
    const remainingSeconds =
      state.demoExpiresAtMs === null
        ? state.demoStatus.expires_in_seconds
        : Math.max(0, Math.floor((state.demoExpiresAtMs - Date.now()) / TIME_UNITS.MS_PER_SECOND));
    if (remainingSeconds <= 0) {
      showDemoLimitModal({
        title: "Demo Session Expired",
        message: "Your temporary demo session expired. Start a new demo or sign in as a manager.",
      });
      return;
    }
    if (state.demoStatus.remaining_edits <= 0) {
      showDemoLimitModal({
        title: "Demo Edit Limit Reached",
        message: `You have used all ${maxEdits} demo edits. Restart the demo or sign in as a manager.`,
      });
      return;
    }
    showAlert(
      `Demo session active: ${state.demoStatus.remaining_edits} edits remaining.`,
      ALERT_TYPES.INFO
    );
  });
}

function bindSearchAndFloorEvents() {
  getEl("product-search-input").addEventListener("input", (evt) => {
    handleSearchInput(evt.target.value);
  });
  getEl("btn-search-clear").addEventListener("click", () => {
    clearSearchState();
    getEl("product-search-input").focus();
  });
  getEl("tab-btn-products").addEventListener("click", () => setDrawerTab(DRAWER_TABS.PRODUCTS));
  getEl("tab-btn-layout").addEventListener("click", () => setDrawerTab(DRAWER_TABS.LAYOUT));

  getEl("filter-row-all").addEventListener("click", () => {
    state.productRowFilter = PRODUCT_ROW_FILTERS.ALL;
    const shelf = getSelectedShelf();
    if (shelf) {
      renderShelfProducts(shelf);
    }
  });
  getEl("filter-row-front").addEventListener("click", () => {
    state.productRowFilter = PRODUCT_ROW_FILTERS.FRONT;
    const shelf = getSelectedShelf();
    if (shelf) {
      renderShelfProducts(shelf);
    }
  });
  getEl("filter-row-back").addEventListener("click", () => {
    state.productRowFilter = PRODUCT_ROW_FILTERS.BACK;
    const shelf = getSelectedShelf();
    if (shelf) {
      renderShelfProducts(shelf);
    }
  });

  getEl("btn-swap-front-back").addEventListener("click", handleSwapFrontBack);

  getEl("shelf-minimap-board").addEventListener("click", (evt) => {
    if (state.isActionLocked || (evt.target instanceof Element && evt.target.closest(".minimap-pin"))) {
      return;
    }
    const shelf = getSelectedShelf();
    if (!shelf || !(shelf.products || []).length) {
      return;
    }
    const targetProduct =
      shelf.products.find((item) => item.product_id === state.selectedProductId) || shelf.products[0];
    const next = computeBoardPosition(evt.clientX, evt.clientY);
    const prevX = formatPosCoord(targetProduct.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X);
    const prevY = formatPosCoord(targetProduct.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y);
    commitProductPosition(shelf, targetProduct, next.posX, next.posY, prevX, prevY);
  });

  getEl("btn-open-add-product").addEventListener("click", () => {
    const shelf = getSelectedShelf();
    if (!shelf) {
      showAlert("Select a shelf first.", ALERT_TYPES.WARNING);
      return;
    }
    openProductModal(shelf.shelf_number, null);
  });
  getEl("btn-mode-toggle").addEventListener("click", toggleEditMode);
  getEl("btn-snap-toggle").addEventListener("click", toggleSnapMode);
  getEl("btn-undo-layout").addEventListener("click", handleUndoLayout);
  getEl("btn-add-shelf").addEventListener("click", () => {
    const store = getActiveStore();
    if (!store) {
      showAlert("Create or select a supermarket first.", ALERT_TYPES.WARNING);
      return;
    }
    if (!state.isEditMode) {
      showAlert("Switch to Edit Mode to add shelves.", ALERT_TYPES.WARNING);
      return;
    }
    getEl("add-shelf-number").value = String(suggestNextShelfNumber(store));
    openModal("modal-add-shelf");
  });
  getEl("btn-zoom-reset").addEventListener("click", () => mapCanvas && mapCanvas.resetZoom());
  getEl("btn-zoom-in").addEventListener(
    "click",
    () => mapCanvas && mapCanvas.zoomBy(CANVAS_CONFIG.ZOOM_STEP_FACTOR)
  );
  getEl("btn-zoom-out").addEventListener(
    "click",
    () => mapCanvas && mapCanvas.zoomBy(1 / CANVAS_CONFIG.ZOOM_STEP_FACTOR)
  );
  getEl("btn-inspector-close").addEventListener("click", () => selectShelfOnMap(null));
}

function bindFormAndModalEvents() {
  getEl("form-new-store").addEventListener("submit", handleCreateStoreSubmit);
  getEl("form-add-shelf").addEventListener("submit", handleAddShelfSubmit);
  getEl("form-product").addEventListener("submit", handleProductSubmit);
  getEl("shelf-edit-form").addEventListener("submit", handleSaveInspectorSubmit);
  getEl("btn-rotate-shelf").addEventListener("click", handleRotateShelfClick);
  getEl("btn-duplicate-shelf").addEventListener("click", handleDuplicateShelfClick);
  getEl("btn-delete-shelf").addEventListener("click", handleDeleteShelfClick);
  getEl("form-login").addEventListener("submit", handleLoginSubmit);

  document.querySelectorAll(".pos-slot-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setModalProductPosition(
        Number(btn.getAttribute("data-pos-x")),
        Number(btn.getAttribute("data-pos-y"))
      );
    });
  });

  getEl("btn-demo-restart").addEventListener("click", handleRestartDemo);
  getEl("btn-demo-signin").addEventListener("click", () => {
    closeModal("modal-demo-limit");
    openModal("modal-login");
  });

  getEl("btn-confirm-accept").addEventListener("click", async () => {
    const cb = state.confirmCallback;
    state.confirmCallback = null;
    closeModal("modal-confirm");
    if (cb) {
      await cb();
    }
  });

  document.querySelectorAll("[data-close-modal]").forEach((button) => {
    button.addEventListener("click", () => {
      closeModal(button.getAttribute("data-close-modal"));
    });
  });
}

function bindGlobalEvents() {
  document.addEventListener("click", (evt) => {
    const wrapper = document.querySelector(".search-wrapper");
    if (wrapper && evt.target instanceof Node && !wrapper.contains(evt.target)) {
      getEl("search-results-panel").hidden = true;
    }
  });

  document.addEventListener("keydown", (evt) => {
    handleModalFocusTrap(evt);

    const activeModal = getVisibleModal();
    if (evt.key === "Escape") {
      if (activeModal) {
        closeModal(activeModal.id);
        return;
      }
      if (!getEl("search-results-panel").hidden) {
        getEl("search-results-panel").hidden = true;
        return;
      }
      if (state.selectedShelfNumber !== null) {
        selectShelfOnMap(null);
      }
      return;
    }

    if (activeModal) {
      return;
    }
    const tag = evt.target && evt.target.tagName ? evt.target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "textarea" || tag === "select") {
      return;
    }

    if ((evt.ctrlKey || evt.metaKey) && !evt.shiftKey && evt.key.toLowerCase() === "z") {
      evt.preventDefault();
      handleUndoLayout();
      return;
    }

    if (evt.key === "Delete" && state.isEditMode && state.selectedShelfNumber !== null) {
      evt.preventDefault();
      handleDeleteShelfClick();
      return;
    }

    if (handleNudgeKey(evt)) {
      return;
    }

    if (evt.key.toLowerCase() === "e") {
      toggleEditMode();
    } else if (evt.key === "0" || evt.key.toLowerCase() === "r") {
      if (mapCanvas) {
        mapCanvas.resetZoom();
      }
    }
  });
}

function bindDomEvents() {
  bindTopBarEvents();
  bindSearchAndFloorEvents();
  bindFormAndModalEvents();
  bindGlobalEvents();
}

async function bootApp() {
  applyTheme(resolveInitialTheme(), { persist: false });
  if (window.matchMedia) {
    const mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    mediaQuery.addEventListener("change", (evt) => {
      if (!getSavedTheme()) {
        applyTheme(evt.matches ? THEME_MODES.DARK : THEME_MODES.LIGHT, { persist: false });
      }
    });
  }
  bindDomEvents();
  setApiLifecycleHandlers({
    onDemoExpired: () => {
      closeAllModals();
      showDemoLimitModal({
        title: "Demo Session Expired",
        message: "Your temporary demo session expired. Start a new demo or sign in as a manager.",
      });
    },
    onDemoLimitReached: () => {
      closeAllModals();
      if (state.demoStatus) {
        state.demoStatus.remaining_edits = 0;
        renderTopBarStatus();
      }
      const maxEdits = state.demoStatus?.max_edits || RUNTIME_CONFIG.demo_limits.max_edits;
      showDemoLimitModal({
        title: "Demo Edit Limit Reached",
        message: `You reached the ${maxEdits}-edit demo limit. Restart the demo or sign in to continue.`,
      });
    },
    onUnauthorized: async () => {
      closeAllModals();
      state.user = null;
      renderTopBarStatus();
      showAlert("Session expired. Switched back to demo mode.", ALERT_TYPES.WARNING);
      try {
        await ensureDemoSession();
      } catch (err) {
        showAlert(err.message || "Failed to start demo session.", ALERT_TYPES.ERROR);
      }
    },
  });

  try {
    const serverConfig = await fetchConfig();
    applyServerConfig(serverConfig);
  } catch {
    showAlert("Using fallback config; backend /config could not be loaded.", ALERT_TYPES.WARNING);
  }
  applyInputConstraintsFromConfig();

  try {
    mapCanvas = new StoreMapCanvas(getEl("map-stage-container"), {
      theme: state.theme,
      onSelectShelf: (shelfNumber) => {
        const nextTab = state.isEditMode ? DRAWER_TABS.LAYOUT : DRAWER_TABS.PRODUCTS;
        selectShelfOnMap(shelfNumber, { tab: shelfNumber === null ? null : nextTab });
      },
      onOpenShelfProducts: (shelfNumber) => {
        triggerHaptic();
        selectShelfOnMap(shelfNumber, { tab: DRAWER_TABS.PRODUCTS, focusDrawer: true });
      },
      onCommitShelfRect: handleShelfCommitRect,
      onDragPreview: renderDragHud,
    });
  } catch (err) {
    showAlert(err.message, ALERT_TYPES.ERROR);
  }

  try {
    await initializeSession();
  } catch (err) {
    showAlert(err.message || "Failed to load store data.", ALERT_TYPES.ERROR);
  }

  if (demoTickTimer === null) {
    demoTickTimer = window.setInterval(renderTopBarStatus, UI_TIMERS.DEMO_TICK_INTERVAL_MS);
  }
}

document.addEventListener("DOMContentLoaded", bootApp);