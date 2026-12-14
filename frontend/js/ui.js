/** Application UI controller, state sync, shelf mini-map, search, and product drawer. */

import {
  addFixture,
  addProduct,
  addShelf,
  batchUpdateShelves,
  cloneStore,
  createDemoSession,
  createStore,
  createTemplate,
  deleteDemoSession,
  deleteFixture,
  deleteProduct,
  deleteShelf,
  deleteTemplate,
  fetchConfig,
  fetchCurrentUser,
  getAuthToken,
  getDemoSessionId,
  getSavedStoreId,
  listStores,
  listTemplates,
  loginManager,
  searchProducts,
  setApiLifecycleHandlers,
  setAuthToken,
  setDemoSessionId,
  setSavedStoreId,
  updateFixture,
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
  FIXTURE_LABELS,
  FIXTURE_OPEN_SIDES,
  FIXTURE_TYPES,
  HTTP_STATUS,
  PRODUCT_POS_LIMITS,
  PRODUCT_ROW_FILTERS,
  ROTATION_CONFIG,
  RUNTIME_CONFIG,
  SHELF_COLORS,
  SHELF_ICONS,
  SHELF_SHAPES,
  SHELF_TYPES,
  STORAGE_KEYS,
  TEXT_LIMITS,
  THEME_MODES,
  TIME_UNITS,
  UI_TIMERS,
  applyServerConfig,
} from "./constants.js";
import { composeStoreExportPng } from "./export.js";
import {
  findNearestFreeShelfRect,
  formatDate,
  formatDurationShort,
  formatPosCoord,
  getProductCoords,
  getProductExpiryInfo,
  getProductSlotLabel,
  getShelfSmartDefaults,
  hideAlert,
  isFrontRow,
  setLoading,
  showAlert,
  snapToGrid,
  triggerHaptic,
  validateCloneForm,
  validateFixtureForm,
  validateFixtureInStore,
  validateLoginForm,
  validateProductForm,
  validateShelfForm,
  validateShelfInStore,
  validateStoreForm,
  validateTemplateForm,
} from "./helpers.js";
import { computeAlignmentBatch, computeAutoLayoutBatch } from "./layout.js";
import { ShelfMinimapController } from "./minimap.js";
import { ProductSearchController } from "./search.js";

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
  templates: [],
  activeStoreId: null,
  selectedShelfNumber: null,
  selectedShelfNumbers: [],
  selectedFixtureId: null,
  selectedProductId: null,
  productRowFilter: PRODUCT_ROW_FILTERS.ALL,
  activeDrawerTab: DRAWER_TABS.PRODUCTS,
  editingProductId: null,
  isEditMode: false,
  snapToGrid: true,
  isMultiSelectMode: false,
  showDimensions: false,
  isBrushEnabled: false,
  activeBrush: {
    shape: SHELF_SHAPES.RECTANGLE,
    shelf_type: SHELF_TYPES.STANDARD,
    color: SHELF_COLORS.EMERALD,
    icon: SHELF_ICONS.BOX,
  },
  lastLayoutUndo: null,
  isActionLocked: false,
  savingShelvesCount: 0,
  confirmCallback: null,
  lastFocusedBeforeModal: null,
  lastFocusedBeforeDrawer: null,
};

let mapCanvas = null;
let minimapController = null;
let searchController = null;
let demoTickTimer = null;
let nudgeCommitTimer = null;
let nudgeOriginSnapshot = null;

function getEl(id) {
  return document.getElementById(id);
}

function getActiveStore() {
  return (
    state.stores.find(
      (store) => store.supermarket_id === state.activeStoreId,
    ) || null
  );
}

function getSelectedShelf() {
  const store = getActiveStore();
  if (!store || state.selectedShelfNumber === null) {
    return null;
  }
  return (
    (store.shelves || []).find(
      (shelf) => shelf.shelf_number === state.selectedShelfNumber,
    ) || null
  );
}

function getSelectedFixture() {
  const store = getActiveStore();
  if (!store || !state.selectedFixtureId) {
    return null;
  }
  return (
    (store.fixtures || []).find(
      (fix) => fix.fixture_id === state.selectedFixtureId,
    ) || null
  );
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
    shelf_type: shelf.shelf_type || SHELF_TYPES.STANDARD,
    color: shelf.color || SHELF_COLORS.EMERALD,
    icon: shelf.icon || SHELF_ICONS.BOX,
  };
}

function recordLayoutUndo(storeId, shelfNumber, previousSnapshot) {
  state.lastLayoutUndo = {
    supermarketId: storeId,
    items: [{ shelfNumber, previous: previousSnapshot }],
  };
  renderModeControls();
}

function recordBatchLayoutUndo(storeId, items) {
  state.lastLayoutUndo = {
    supermarketId: storeId,
    items,
  };
  renderModeControls();
}

function clearLayoutUndoIfStale(storeId = null, shelfNumber = null) {
  if (!state.lastLayoutUndo) {
    return;
  }
  if (storeId !== null && state.lastLayoutUndo.supermarketId !== storeId) {
    state.lastLayoutUndo = null;
  } else if (
    shelfNumber !== null &&
    (state.lastLayoutUndo.items || []).some(
      (entry) => entry.shelfNumber === shelfNumber,
    )
  ) {
    state.lastLayoutUndo = null;
  }
  renderModeControls();
}

function showWarningsToastIfAny(warnings) {
  if (Array.isArray(warnings) && warnings.length > 0) {
    showAlert(warnings[0], ALERT_TYPES.WARNING);
  }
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
  if (
    window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: dark)").matches
  ) {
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
  btn.setAttribute(
    "aria-label",
    isDark ? "Switch to light theme" : "Switch to dark theme",
  );
}

function applyTheme(themeMode, { persist = false } = {}) {
  const nextTheme =
    themeMode === THEME_MODES.DARK ? THEME_MODES.DARK : THEME_MODES.LIGHT;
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

function getDemoRemainingSeconds() {
  if (!state.demoStatus) {
    return 0;
  }
  if (state.demoExpiresAtMs === null) {
    return state.demoStatus.expires_in_seconds;
  }
  return Math.max(
    0,
    Math.floor((state.demoExpiresAtMs - Date.now()) / TIME_UNITS.MS_PER_SECOND),
  );
}

function applyDemoStatusFromPayload(payload) {
  if (payload && payload.demo_status) {
    updateDemoStatus(payload.demo_status);
  }
}

function applyShelfResponse(shelf, updated) {
  Object.assign(shelf, {
    label: updated.label,
    x: updated.x,
    y: updated.y,
    width: updated.width,
    height: updated.height,
    shape: updated.shape,
    rotation: updated.rotation,
    shelf_type: updated.shelf_type,
    color: updated.color,
    icon: updated.icon,
    warnings: updated.warnings || [],
  });
  applyDemoStatusFromPayload(updated);
}

function renderColorSwatches(
  containerId,
  inputId,
  selectedColor,
  disabled = false,
) {
  const container = getEl(containerId);
  const hiddenInput = getEl(inputId);
  if (!container || !hiddenInput) {
    return;
  }
  hiddenInput.value = selectedColor;
  container.textContent = "";
  const palette = RUNTIME_CONFIG.shelf_color_palette || [];
  for (const preset of palette) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "color-swatch-btn";
    if (preset.name === selectedColor) {
      btn.classList.add("is-selected");
    }
    btn.style.backgroundColor = preset.hex;
    btn.title = preset.label;
    btn.setAttribute("aria-label", `${preset.label} color`);
    btn.disabled = disabled;
    btn.addEventListener("click", () => {
      hiddenInput.value = preset.name;
      renderColorSwatches(containerId, inputId, preset.name, disabled);
    });
    container.appendChild(btn);
  }
}

function showDemoExpiredPrompt() {
  showDemoLimitModal({
    title: "Demo Session Expired",
    message:
      "Your temporary demo session expired. Start a new demo or sign in as a manager.",
  });
}

function showDemoEditLimitPrompt() {
  const maxEdits =
    state.demoStatus?.max_edits || RUNTIME_CONFIG.demo_limits.max_edits;
  showDemoLimitModal({
    title: "Demo Edit Limit Reached",
    message: `You reached the ${maxEdits}-edit demo limit. Restart the demo or sign in to continue.`,
  });
}

function updateDemoStatus(demoStatus) {
  if (!demoStatus) {
    return;
  }
  state.demoStatus = demoStatus;
  state.demoExpiresAtMs =
    Date.now() +
    Math.max(0, demoStatus.expires_in_seconds) * TIME_UNITS.MS_PER_SECOND;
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

  const remainingSeconds = getDemoRemainingSeconds();
  const { remaining_edits: left, max_edits: max } = state.demoStatus;

  demoBadge.textContent = `Demo: ${left}/${max} edits left · ${formatDurationShort(remainingSeconds)}`;
  demoBadge.classList.toggle(
    "is-exhausted",
    left <= 0 || remainingSeconds <= 0,
  );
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
    emptyText.textContent =
      "Create a supermarket using 'New Store' to start mapping shelves.";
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
  const dimsBtn = getEl("btn-dims-toggle");
  const editToolsBar = getEl("edit-tools-bar");
  const alignToolsBar = getEl("align-tools-bar");
  const multiBtn = getEl("btn-multi-select");
  const brushBtn = getEl("btn-brush-mode");
  const hasStore = Boolean(getActiveStore());

  modeLabel.textContent = state.isEditMode ? "Edit Mode" : "View Mode";
  modeBtn.classList.toggle("is-editing", state.isEditMode);
  addShelfBtn.disabled = state.isActionLocked || !hasStore;
  getEl("btn-clone-store").disabled = state.isActionLocked || !hasStore;
  getEl("btn-export-png").disabled = state.isActionLocked || !hasStore;

  snapBtn.classList.toggle("is-snap-on", state.snapToGrid);
  snapBtn.setAttribute("aria-pressed", state.snapToGrid ? "true" : "false");
  getEl("snap-toggle-label").textContent = state.snapToGrid ? "Snap" : "Free";

  dimsBtn.classList.toggle("is-active-toggle", state.showDimensions);
  dimsBtn.setAttribute("aria-pressed", state.showDimensions ? "true" : "false");

  editToolsBar.hidden = !state.isEditMode || !hasStore;
  multiBtn.classList.toggle("is-active-toggle", state.isMultiSelectMode);
  multiBtn.setAttribute(
    "aria-pressed",
    state.isMultiSelectMode ? "true" : "false",
  );
  brushBtn.classList.toggle("is-active-toggle", state.isBrushEnabled);
  brushBtn.setAttribute(
    "aria-pressed",
    state.isBrushEnabled ? "true" : "false",
  );

  const multiCount = state.selectedShelfNumbers.length;
  alignToolsBar.hidden = !state.isEditMode || multiCount < 2;
  getEl("align-count-badge").textContent = `${multiCount} selected`;

  const canUndo =
    state.isEditMode &&
    !state.isActionLocked &&
    Boolean(state.lastLayoutUndo) &&
    state.lastLayoutUndo.supermarketId === state.activeStoreId;
  undoBtn.disabled = !canUndo;
}

function setDrawerTab(tabName) {
  state.activeDrawerTab =
    tabName === DRAWER_TABS.LAYOUT ? DRAWER_TABS.LAYOUT : DRAWER_TABS.PRODUCTS;
  const isProducts = state.activeDrawerTab === DRAWER_TABS.PRODUCTS;

  getEl("tab-btn-products").classList.toggle("is-active", isProducts);
  getEl("tab-btn-products").setAttribute(
    "aria-selected",
    isProducts ? "true" : "false",
  );
  getEl("tab-btn-layout").classList.toggle("is-active", !isProducts);
  getEl("tab-btn-layout").setAttribute(
    "aria-selected",
    !isProducts ? "true" : "false",
  );

  getEl("tab-panel-products").hidden = !isProducts;
  getEl("tab-panel-layout").hidden = isProducts;
}

async function commitProductPosition(
  shelf,
  product,
  nextX,
  nextY,
  prevX,
  prevY,
) {
  const store = getActiveStore();
  if (!store) {
    return;
  }
  await withActionLock(async () => {
    try {
      const updated = await updateProduct(
        store.supermarket_id,
        product.product_id,
        {
          pos_x: nextX,
          pos_y: nextY,
        },
      );
      applyDemoStatusFromPayload(updated);
      replaceProductInStore(store, updated);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(
        `Moved '${updated.name}' to ${getProductSlotLabel(updated.pos_x, updated.pos_y)}.`,
        ALERT_TYPES.SUCCESS,
      );
    } catch (err) {
      product.pos_x = prevX;
      product.pos_y = prevY;
      if (minimapController) {
        minimapController.render(shelf);
      }
      showAlert(
        err.message || "Could not update product position.",
        ALERT_TYPES.ERROR,
      );
    }
  });
}

function renderFilterPills() {
  getEl("filter-row-all").classList.toggle(
    "is-active",
    state.productRowFilter === PRODUCT_ROW_FILTERS.ALL,
  );
  getEl("filter-row-front").classList.toggle(
    "is-active",
    state.productRowFilter === PRODUCT_ROW_FILTERS.FRONT,
  );
  getEl("filter-row-back").classList.toggle(
    "is-active",
    state.productRowFilter === PRODUCT_ROW_FILTERS.BACK,
  );
}

function renderShelfProducts(shelf) {
  const listEl = getEl("shelf-products-list");
  const emptyEl = getEl("shelf-products-empty");
  const summaryEl = getEl("shelf-products-summary");
  const addBtn = getEl("btn-open-add-product");
  const allProducts = shelf.products || [];

  if (minimapController) {
    minimapController.render(shelf);
  }
  renderFilterPills();

  const frontCount = allProducts.filter((item) =>
    isFrontRow(item.pos_y),
  ).length;
  const backCount = allProducts.length - frontCount;

  const filtered = allProducts.filter((item) => {
    if (state.productRowFilter === PRODUCT_ROW_FILTERS.FRONT) {
      return isFrontRow(item.pos_y);
    }
    if (state.productRowFilter === PRODUCT_ROW_FILTERS.BACK) {
      return !isFrontRow(item.pos_y);
    }
    return true;
  });

  listEl.textContent = "";
  addBtn.disabled = state.isActionLocked;
  summaryEl.textContent = `${allProducts.length} total (${frontCount} front · ${backCount} back)`;
  emptyEl.hidden = filtered.length > 0;

  for (const product of filtered) {
    const expiryInfo = getProductExpiryInfo(product.expiration_date);
    const { posX, posY } = getProductCoords(product);
    const front = isFrontRow(posY);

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
    flipBtn.textContent = front ? "To Back" : "To Front";
    flipBtn.disabled = state.isActionLocked;
    flipBtn.addEventListener("click", () => {
      const targetY = front
        ? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y
        : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y;
      commitProductPosition(shelf, product, posX, targetY, posX, posY);
    });

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn btn-secondary";
    editBtn.textContent = "Edit";
    editBtn.disabled = state.isActionLocked;
    editBtn.addEventListener("click", () =>
      openProductModal(shelf.shelf_number, product),
    );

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

function renderFixtureInspector(fixture) {
  const panel = getEl("shelf-inspector");
  if (panel.hidden && document.activeElement instanceof HTMLElement) {
    state.lastFocusedBeforeDrawer = document.activeElement;
  }
  panel.hidden = false;
  getEl("inspector-title").textContent =
    `${FIXTURE_LABELS[fixture.fixture_type] || fixture.fixture_type}${fixture.label ? ` — ${fixture.label}` : ""}`;
  document.querySelector(".drawer-tabs").hidden = true;
  getEl("tab-panel-products").hidden = true;
  getEl("tab-panel-layout").hidden = true;
  getEl("fixture-inspector-panel").hidden = false;

  getEl("edit-fixture-label").value = fixture.label || "";
  getEl("edit-fixture-type").value = fixture.fixture_type;
  getEl("edit-fixture-rotation").value = String(fixture.rotation ?? 0);
  getEl("edit-fixture-open-side").value = fixture.open_side || FIXTURE_OPEN_SIDES.LEFT;
  getEl("edit-fixture-x").value = String(fixture.x);
  getEl("edit-fixture-y").value = String(fixture.y);
  getEl("edit-fixture-w").value = String(fixture.width);
  getEl("edit-fixture-h").value = String(fixture.height);

  const canEdit = state.isEditMode && !state.isActionLocked;
  for (const id of [
    "edit-fixture-label",
    "edit-fixture-type",
    "edit-fixture-rotation",
    "edit-fixture-open-side",
    "edit-fixture-x",
    "edit-fixture-y",
    "edit-fixture-w",
    "edit-fixture-h",
    "btn-save-fixture",
    "btn-delete-fixture",
  ]) {
    getEl(id).disabled = !canEdit;
  }
  getEl("fixture-readonly-hint").hidden = state.isEditMode;
}

function renderInspector({ focusDrawer = false } = {}) {
  const panel = getEl("shelf-inspector");
  const fixture = getSelectedFixture();
  if (fixture) {
    renderFixtureInspector(fixture);
    return;
  }

  const shelf = getSelectedShelf();
  const isMulti = state.selectedShelfNumbers.length > 1;
  if (!shelf || isMulti) {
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
  getEl("fixture-inspector-panel").hidden = true;
  document.querySelector(".drawer-tabs").hidden = false;
  getEl("inspector-title").textContent = `Shelf #${shelf.shelf_number} — ${shelf.label}`;
  setDrawerTab(state.activeDrawerTab);
  renderShelfProducts(shelf);

  const canEdit = state.isEditMode && !state.isActionLocked;
  const shelfColor = shelf.color || SHELF_COLORS.EMERALD;
  getEl("edit-shelf-label").value = shelf.label;
  getEl("edit-shelf-shape").value = shelf.shape || SHELF_SHAPES.RECTANGLE;
  getEl("edit-shelf-rotation").value = String(shelf.rotation ?? 0);
  getEl("edit-shelf-type").value = shelf.shelf_type || SHELF_TYPES.STANDARD;
  getEl("edit-shelf-icon").value = shelf.icon || SHELF_ICONS.BOX;
  renderColorSwatches("edit-shelf-color-swatches", "edit-shelf-color", shelfColor, !canEdit);
  getEl("edit-shelf-x").value = String(shelf.x);
  getEl("edit-shelf-y").value = String(shelf.y);
  getEl("edit-shelf-w").value = String(shelf.width);
  getEl("edit-shelf-h").value = String(shelf.height);

  const warningsBox = getEl("shelf-warnings-box");
  const warnings = shelf.warnings || [];
  warningsBox.textContent = warnings.join(" ");
  warningsBox.hidden = warnings.length === 0;

  for (const id of [
    "edit-shelf-label",
    "edit-shelf-shape",
    "edit-shelf-rotation",
    "edit-shelf-type",
    "edit-shelf-icon",
    "edit-shelf-x",
    "edit-shelf-y",
    "edit-shelf-w",
    "edit-shelf-h",
    "btn-rotate-shelf",
    "btn-duplicate-shelf",
    "btn-save-as-template",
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
  state.selectedFixtureId = null;
  state.selectedShelfNumber = shelfNumber;
  state.selectedShelfNumbers = shelfNumber !== null && shelfNumber !== undefined ? [shelfNumber] : [];
  if (mapCanvas) {
    mapCanvas.selectShelf(shelfNumber);
  }
  renderModeControls();
  renderInspector({ focusDrawer });
}

function selectMultipleShelvesOnMap(shelfNumbers) {
  clearPendingNudgeTimer();
  state.selectedFixtureId = null;
  state.selectedProductId = null;
  const cleaned = (shelfNumbers || []).filter((n) => n !== null && n !== undefined);
  state.selectedShelfNumbers = cleaned;
  state.selectedShelfNumber = cleaned.length > 0 ? cleaned[cleaned.length - 1] : null;
  if (mapCanvas) {
    mapCanvas.selectShelves(cleaned);
  }
  renderModeControls();
  renderInspector();
}

function selectFixtureOnMap(fixtureId) {
  clearPendingNudgeTimer();
  state.selectedShelfNumber = null;
  state.selectedShelfNumbers = [];
  state.selectedProductId = null;
  state.selectedFixtureId = fixtureId || null;
  if (mapCanvas) {
    mapCanvas.selectFixture(fixtureId);
  }
  renderModeControls();
  renderInspector();
}

function selectActiveStore(storeId) {
  if (searchController) {
    searchController.clear();
  }
  clearPendingNudgeTimer();
  state.activeStoreId = storeId;
  state.selectedShelfNumber = null;
  state.selectedShelfNumbers = [];
  state.selectedFixtureId = null;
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
    if (state.selectedShelfNumbers.length > 1) {
      mapCanvas.selectShelves(state.selectedShelfNumbers);
    } else if (state.selectedShelfNumber !== null) {
      mapCanvas.selectShelf(state.selectedShelfNumber);
    } else if (state.selectedFixtureId !== null) {
      mapCanvas.selectFixture(state.selectedFixtureId);
    }
  }
  renderStoreSwitcher();
  renderStoreSummary();
  renderEmptyMapHint();
  renderModeControls();
  renderInspector();
}

function getVisibleModal() {
  return (
    Array.from(document.querySelectorAll(".modal-backdrop")).find(
      (el) => !el.hidden,
    ) || null
  );
}

function getFocusableElements(container) {
  return Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
    (el) => el instanceof HTMLElement && el.offsetParent !== null,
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
  const firstInput = focusables.find(
    (el) => el.tagName === "INPUT" || el.tagName === "SELECT",
  );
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
  if (
    state.lastFocusedBeforeModal &&
    document.contains(state.lastFocusedBeforeModal)
  ) {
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
  if (
    evt.shiftKey &&
    (document.activeElement === first ||
      !activeModal.contains(document.activeElement))
  ) {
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
    getEl("btn-clone-store"),
    getEl("btn-export-png"),
    getEl("btn-auth-action"),
    getEl("btn-add-shelf"),
    getEl("btn-undo-layout"),
    getEl("btn-add-fixture"),
    getEl("btn-templates-open"),
    getEl("btn-auto-layout-open"),
    getEl("btn-submit-store"),
    getEl("btn-submit-shelf"),
    getEl("btn-submit-fixture"),
    getEl("btn-submit-auto-layout"),
    getEl("btn-submit-clone"),
    getEl("btn-submit-product"),
    getEl("btn-submit-login"),
    getEl("btn-rotate-shelf"),
    getEl("btn-duplicate-shelf"),
    getEl("btn-save-as-template"),
    getEl("btn-save-shelf"),
    getEl("btn-delete-shelf"),
    getEl("btn-save-fixture"),
    getEl("btn-delete-fixture"),
    getEl("btn-open-add-product"),
    getEl("btn-swap-front-back"),
    getEl("btn-demo-restart"),
    getEl("btn-confirm-accept"),
    ...document.querySelectorAll("[data-align]"),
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

async function loadTemplatesSafe() {
  try {
    const resp = await listTemplates();
    state.templates = resp.templates || [];
    applyDemoStatusFromPayload(resp);
    renderTemplateSelectOptions();
  } catch {
    state.templates = [];
  }
}

async function loadStoresAndRender() {
  const payload = await listStores();
  state.stores = payload.stores || [];
  applyDemoStatusFromPayload(payload);
  const savedId = getSavedStoreId();
  const hasSaved = state.stores.some((store) => store.supermarket_id === savedId);
  const nextId = hasSaved
    ? savedId
    : state.stores.length > 0
      ? state.stores[0].supermarket_id
      : null;
  selectActiveStore(nextId);
  await loadTemplatesSafe();
}

async function ensureDemoSession() {
  state.user = null;
  const existingId = getDemoSessionId();
  if (existingId) {
    try {
      await loadStoresAndRender();
      return;
    } catch (err) {
      if (
        err.code !== ERROR_CODES.DEMO_EXPIRED &&
        err.status !== HTTP_STATUS.GONE
      ) {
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
  const fixtureLimits = RUNTIME_CONFIG.fixture_limits;
  const aisleLimits = RUNTIME_CONFIG.aisle_limits;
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

  for (const id of [
    "add-shelf-x",
    "add-shelf-y",
    "edit-shelf-x",
    "edit-shelf-y",
    "add-fixture-x",
    "add-fixture-y",
    "edit-fixture-x",
    "edit-fixture-y",
  ]) {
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
  for (const id of ["add-fixture-w", "edit-fixture-w"]) {
    getEl(id).min = String(fixtureLimits.min_width_m);
    getEl(id).max = String(fixtureLimits.max_width_m);
    getEl(id).step = step;
  }
  for (const id of ["add-fixture-h", "edit-fixture-h"]) {
    getEl(id).min = String(fixtureLimits.min_height_m);
    getEl(id).max = String(fixtureLimits.max_height_m);
    getEl(id).step = step;
  }

  for (const id of ["auto-layout-min-gap", "auto-layout-max-gap"]) {
    getEl(id).min = String(aisleLimits.min_gap_m);
    getEl(id).max = String(aisleLimits.max_gap_m);
    getEl(id).step = step;
  }
  getEl("auto-layout-min-gap").value = String(aisleLimits.default_gap_m);
  getEl("auto-layout-max-gap").value = String(Math.min(aisleLimits.max_gap_m, aisleLimits.default_gap_m * 2));

  getEl("new-store-name").maxLength = TEXT_LIMITS.MAX_NAME;
  getEl("new-store-location").maxLength = TEXT_LIMITS.MAX_LOCATION;
  getEl("clone-store-name").maxLength = TEXT_LIMITS.MAX_NAME;
  getEl("clone-store-location").maxLength = TEXT_LIMITS.MAX_LOCATION;
  getEl("add-shelf-label").maxLength = TEXT_LIMITS.MAX_LABEL;
  getEl("edit-shelf-label").maxLength = TEXT_LIMITS.MAX_LABEL;
  getEl("add-fixture-label").maxLength = TEXT_LIMITS.MAX_LABEL;
  getEl("edit-fixture-label").maxLength = TEXT_LIMITS.MAX_LABEL;
  getEl("login-username").minLength = TEXT_LIMITS.MIN_USERNAME;
  getEl("login-username").maxLength = TEXT_LIMITS.MAX_USERNAME;
  getEl("login-password").minLength = TEXT_LIMITS.MIN_PASSWORD;
  getEl("login-password").maxLength = TEXT_LIMITS.MAX_PASSWORD_BYTES;
  getEl("product-name").maxLength = TEXT_LIMITS.MAX_NAME;
  getEl("product-barcode").minLength = barcodeLimits.min_length;
  getEl("product-barcode").maxLength = barcodeLimits.max_length;
  getEl("product-search-input").maxLength = TEXT_LIMITS.MAX_NAME;
  renderColorSwatches("add-shelf-color-swatches", "add-shelf-color", SHELF_COLORS.EMERALD);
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
  getEl("product-pos-readout").textContent =
    `${getProductSlotLabel(safeX, safeY)} (${safeX}, ${safeY})`;

  document.querySelectorAll(".pos-slot-btn").forEach((btn) => {
    const bx = Number(btn.getAttribute("data-pos-x"));
    const by = Number(btn.getAttribute("data-pos-y"));
    const sameRow = isFrontRow(by) === isFrontRow(safeY);
    const closeX =
      Math.abs(bx - safeX) < PRODUCT_POS_LIMITS.SLOT_MATCH_TOLERANCE;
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
  getEl("product-modal-title").textContent = product
    ? "Edit Product"
    : "Add Product";
  getEl("btn-submit-product").textContent = product
    ? "Save Changes"
    : "Add Product";

  getEl("product-name").value = product ? product.name : "";
  getEl("product-barcode").value = product ? product.barcode : "";
  getEl("product-expiry").value = product
    ? formatDate(product.expiration_date)
    : formatDate(new Date());
  populateProductShelfOptions(
    store,
    product ? product.shelf_number : defaultShelfNumber,
  );
  setModalProductPosition(
    product
      ? (product.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X)
      : PRODUCT_POS_LIMITS.SLOT_CENTER_X,
    product
      ? (product.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y)
      : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y,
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
        const updated = await updateProduct(
          store.supermarket_id,
          state.editingProductId,
          payload,
        );
        applyDemoStatusFromPayload(updated);
        replaceProductInStore(store, updated);
        state.selectedShelfNumber = updated.shelf_number;
        state.selectedProductId = updated.product_id;
        closeModal("modal-product");
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(`Updated '${updated.name}'.`, ALERT_TYPES.SUCCESS);
      } else {
        const created = await addProduct(store.supermarket_id, payload);
        applyDemoStatusFromPayload(created);
        addProductToLocalStore(store, created);
        state.selectedShelfNumber = created.shelf_number;
        state.selectedProductId = created.product_id;
        closeModal("modal-product");
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(
          `Added '${created.name}' to Shelf #${created.shelf_number}.`,
          ALERT_TYPES.SUCCESS,
        );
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
  const selected = products.find(
    (item) => item.product_id === state.selectedProductId,
  );
  if (selected) {
    const { posX: curX, posY: curY } = getProductCoords(selected);
    const nextY = isFrontRow(curY)
      ? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y
      : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y;
    await commitProductPosition(shelf, selected, curX, nextY, curX, curY);
    return;
  }

  const backItems = products
    .filter((p) => !isFrontRow(p.pos_y))
    .sort((a, b) => a.expiration_date.localeCompare(b.expiration_date));
  const frontItems = products
    .filter((p) => isFrontRow(p.pos_y))
    .sort((a, b) => b.expiration_date.localeCompare(a.expiration_date));

  if (backItems.length > 0 && frontItems.length > 0) {
    const oldestBack = backItems[0];
    const newestFront = frontItems[0];
    const backY = formatPosCoord(
      oldestBack.pos_y ?? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y,
    );
    const frontY = formatPosCoord(
      newestFront.pos_y ?? PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y,
    );
    await withActionLock(async () => {
      try {
        const resA = await updateProduct(
          store.supermarket_id,
          oldestBack.product_id,
          {
            pos_y: frontY,
          },
        );
        const resB = await updateProduct(
          store.supermarket_id,
          newestFront.product_id,
          {
            pos_y: backY,
          },
        );
        applyDemoStatusFromPayload(resB.demo_status ? resB : resA);
        replaceProductInStore(store, resA);
        replaceProductInStore(store, resB);
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(
          `Rotated '${resA.name}' to Front and '${resB.name}' to Back.`,
          ALERT_TYPES.SUCCESS,
        );
      } catch (err) {
        showAlert(
          err.message || "Could not swap front and back items.",
          ALERT_TYPES.ERROR,
        );
      }
    });
    return;
  }

  const fallback = backItems[0] || frontItems[0];
  const { posX: fx, posY: fy } = getProductCoords(fallback);
  const targetY = isFrontRow(fy)
    ? PRODUCT_POS_LIMITS.BACK_DEFAULT_Y
    : PRODUCT_POS_LIMITS.FRONT_DEFAULT_Y;
  await commitProductPosition(shelf, fallback, fx, targetY, fx, fy);
}

function removeProductFromLocalStore(store, productId) {
  for (const shelf of store.shelves || []) {
    shelf.products = (shelf.products || []).filter(
      (item) => item.product_id !== productId,
    );
  }
}

function addProductToLocalStore(store, product) {
  const targetShelf = (store.shelves || []).find(
    (shelf) => shelf.shelf_number === product.shelf_number,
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
          const result = await deleteProduct(
            store.supermarket_id,
            product.product_id,
          );
          applyDemoStatusFromPayload(result);
          removeProductFromLocalStore(store, product.product_id);
          if (state.selectedProductId === product.product_id) {
            state.selectedProductId = null;
          }
          syncStoreDataToCanvas();
          triggerHaptic();
          showAlert(`Removed '${product.name}'.`, ALERT_TYPES.SUCCESS);
        } catch (err) {
          showAlert(
            err.message || "Could not remove product.",
            ALERT_TYPES.ERROR,
          );
        }
      });
    },
  });
}

function initControllers() {
  minimapController = new ShelfMinimapController(
    {
      boardEl: getEl("shelf-minimap-board"),
      pinsEl: getEl("shelf-minimap-pins"),
      statusEl: getEl("minimap-status"),
      swapBtnEl: getEl("btn-swap-front-back"),
    },
    {
      getSelectedShelf,
      getSelectedProductId: () => state.selectedProductId,
      isLocked: () => state.isActionLocked,
      onSelectProduct: (productId, { rerenderList }) => {
        state.selectedProductId = productId;
        if (rerenderList) {
          const shelf = getSelectedShelf();
          if (shelf) {
            renderShelfProducts(shelf);
          }
        }
      },
      onCommitPosition: commitProductPosition,
      onSwapFrontBack: handleSwapFrontBack,
    },
  );

  searchController = new ProductSearchController(
    {
      wrapperEl: document.querySelector(".search-wrapper"),
      inputEl: getEl("product-search-input"),
      clearBtnEl: getEl("btn-search-clear"),
      loadingPillEl: getEl("search-loading-pill"),
      resultsPanelEl: getEl("search-results-panel"),
    },
    {
      getActiveStore,
      fetchProducts: searchProducts,
      onResultsHighlighted: (shelfNumbers) => {
        if (mapCanvas) {
          mapCanvas.setHighlightedShelves(shelfNumbers);
        }
      },
      onDemoStatus: applyDemoStatusFromPayload,
      onSelectProduct: (product) => {
        triggerHaptic();
        state.selectedProductId = product.product_id;
        selectShelfOnMap(product.shelf_number, {
          tab: DRAWER_TABS.PRODUCTS,
          focusDrawer: true,
        });
      },
      onError: (msg) => showAlert(msg, ALERT_TYPES.ERROR),
    },
  );
}

async function handleShelfCommitRect(shelfNumber, nextRect, prevRect) {
  const store = getActiveStore();
  if (!store) {
    return;
  }
  const shelf = (store.shelves || []).find(
    (item) => item.shelf_number === shelfNumber,
  );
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
    const updated = await updateShelf(store.supermarket_id, shelfNumber, {
      rect: nextRect,
    });
    applyShelfResponse(shelf, updated);
    recordLayoutUndo(store.supermarket_id, shelfNumber, prevSnapshot);
    triggerHaptic();
    showAlert(`Saved Shelf #${shelfNumber}.`, ALERT_TYPES.SUCCESS);
  } catch (err) {
    // Revert locally stored geometry when server rejects update.
    Object.assign(shelf, prevRect);
    showAlert(
      err.message || "Failed to save shelf position.",
      ALERT_TYPES.ERROR,
    );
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
  const step = state.snapToGrid
    ? RUNTIME_CONFIG.grid_snap_step_m
    : CANVAS_CONFIG.FINE_SNAP_STEP_M;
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
      applyDemoStatusFromPayload(created);
      state.stores.push(created);
      closeModal("modal-new-store");
      getEl("form-new-store").reset();
      selectActiveStore(created.supermarket_id);
      triggerHaptic();
      showAlert(`Created '${created.name}'.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(
        err.message || "Could not create supermarket.",
        ALERT_TYPES.ERROR,
      );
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
  const shelfType = getEl("add-shelf-type").value;
  const color = getEl("add-shelf-color").value;
  const icon = getEl("add-shelf-icon").value;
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
    shelfType,
    color,
    icon,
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
        shelf_type: shelfType,
        color,
        icon,
      });
      applyDemoStatusFromPayload(created);
      if (state.isBrushEnabled) {
        state.activeBrush = { shape, shelf_type: shelfType, color, icon };
      }
      store.shelves = [...(store.shelves || []), created];
      state.selectedShelfNumber = created.shelf_number;
      state.selectedShelfNumbers = [created.shelf_number];
      state.activeDrawerTab = DRAWER_TABS.LAYOUT;
      closeModal("modal-add-shelf");
      getEl("form-add-shelf").reset();
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Added Shelf #${created.shelf_number}.`, ALERT_TYPES.SUCCESS);
      showWarningsToastIfAny(created.warnings);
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
  const shelfType = getEl("edit-shelf-type").value;
  const color = getEl("edit-shelf-color").value;
  const icon = getEl("edit-shelf-icon").value;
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
    shelfType,
    color,
    icon,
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
        shelf_type: shelfType,
        color,
        icon,
      });
      applyShelfResponse(shelf, updated);
      if (state.isBrushEnabled) {
        state.activeBrush = { shape, shelf_type: shelfType, color, icon };
      }
      recordLayoutUndo(store.supermarket_id, shelf.shelf_number, prevSnapshot);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Updated Shelf #${shelf.shelf_number}.`, ALERT_TYPES.SUCCESS);
      showWarningsToastIfAny(updated.warnings);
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
  const nextRotation =
    ((shelf.rotation ?? 0) + ROTATION_CONFIG.STEP_DEG) %
    ROTATION_CONFIG.FULL_DEG;

  await withActionLock(async () => {
    try {
      const updated = await updateShelf(
        store.supermarket_id,
        shelf.shelf_number,
        {
          rotation: nextRotation,
        },
      );
      applyShelfResponse(shelf, updated);
      recordLayoutUndo(store.supermarket_id, shelf.shelf_number, prevSnapshot);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(
        `Rotated Shelf #${shelf.shelf_number} to ${updated.rotation}°.`,
        ALERT_TYPES.SUCCESS,
      );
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
  const step = state.snapToGrid
    ? RUNTIME_CONFIG.grid_snap_step_m
    : CANVAS_CONFIG.FINE_SNAP_STEP_M;
  const freeRect = findNearestFreeShelfRect(store, shelf, step);

  if (!freeRect) {
    getEl("add-shelf-number").value = String(nextNum);
    getEl("add-shelf-label").value = nextLabel;
    getEl("add-shelf-shape").value = shelf.shape || SHELF_SHAPES.RECTANGLE;
    getEl("add-shelf-rotation").value = String(shelf.rotation ?? 0);
    getEl("add-shelf-type").value = shelf.shelf_type || SHELF_TYPES.STANDARD;
    getEl("add-shelf-icon").value = shelf.icon || SHELF_ICONS.BOX;
    renderColorSwatches(
      "add-shelf-color-swatches",
      "add-shelf-color",
      shelf.color || SHELF_COLORS.EMERALD,
    );
    getEl("add-shelf-w").value = String(shelf.width);
    getEl("add-shelf-h").value = String(shelf.height);
    openModal("modal-add-shelf");
    showAlert(
      "Floor is tight around this shelf. Choose coordinates to place the copy.",
      ALERT_TYPES.INFO,
    );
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
        shelf_type: shelf.shelf_type || SHELF_TYPES.STANDARD,
        color: shelf.color || SHELF_COLORS.EMERALD,
        icon: shelf.icon || SHELF_ICONS.BOX,
      });
      applyDemoStatusFromPayload(created);
      store.shelves = [...(store.shelves || []), created];
      state.selectedShelfNumber = created.shelf_number;
      state.selectedShelfNumbers = [created.shelf_number];
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Duplicated as Shelf #${created.shelf_number}.`, ALERT_TYPES.SUCCESS);
      showWarningsToastIfAny(created.warnings);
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
  const undoItems = undo.items || [];
  if (undoItems.length === 0) {
    clearLayoutUndoIfStale();
    return;
  }

  if (undoItems.length === 1) {
    const entry = undoItems[0];
    const shelf = (store.shelves || []).find((item) => item.shelf_number === entry.shelfNumber);
    if (!shelf) {
      clearLayoutUndoIfStale();
      return;
    }
    const prev = entry.previous;
    await withActionLock(async () => {
      try {
        const updated = await updateShelf(store.supermarket_id, shelf.shelf_number, {
          label: prev.label,
          rect: { x: prev.x, y: prev.y, width: prev.width, height: prev.height },
          shape: prev.shape,
          rotation: prev.rotation,
          shelf_type: prev.shelf_type,
          color: prev.color,
          icon: prev.icon,
        });
        applyShelfResponse(shelf, updated);
        state.lastLayoutUndo = null;
        syncStoreDataToCanvas();
        triggerHaptic();
        showAlert(`Reverted Shelf #${shelf.shelf_number} layout change.`, ALERT_TYPES.INFO);
      } catch (err) {
        showAlert(err.message || "Could not undo shelf move.", ALERT_TYPES.ERROR);
      }
    });
    return;
  }

  const batchPayload = undoItems.map((entry) => ({
    shelf_number: entry.shelfNumber,
    rect: {
      x: entry.previous.x,
      y: entry.previous.y,
      width: entry.previous.width,
      height: entry.previous.height,
    },
    rotation: entry.previous.rotation,
  }));

  await withActionLock(async () => {
    try {
      const resp = await batchUpdateShelves(store.supermarket_id, batchPayload);
      applyDemoStatusFromPayload(resp);
      for (const updatedShelf of resp.shelves || []) {
        const target = (store.shelves || []).find(
          (item) => item.shelf_number === updatedShelf.shelf_number
        );
        if (target) {
          applyShelfResponse(target, updatedShelf);
        }
      }
      state.lastLayoutUndo = null;
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Reverted batch layout change (${batchPayload.length} shelves).`, ALERT_TYPES.INFO);
    } catch (err) {
      showAlert(err.message || "Could not undo batch layout change.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleFixtureCommitRect(fixtureId, nextRect, prevRect) {
  const store = getActiveStore();
  if (!store) {
    return;
  }
  const fixture = (store.fixtures || []).find((item) => item.fixture_id === fixtureId);
  if (!fixture) {
    return;
  }
  const localErr = validateFixtureInStore({
    store,
    fixtureId,
    fixtureType: fixture.fixture_type,
    rect: nextRect,
    rotation: fixture.rotation,
  });
  if (localErr) {
    showAlert(localErr, ALERT_TYPES.WARNING);
    syncStoreDataToCanvas();
    return;
  }

  Object.assign(fixture, nextRect);
  renderInspector();
  state.savingShelvesCount += 1;
  syncSavingIndicator();
  if (mapCanvas) {
    mapCanvas.setFixtureSaving(fixtureId, true);
  }
  try {
    const updated = await updateFixture(store.supermarket_id, fixtureId, { rect: nextRect });
    applyDemoStatusFromPayload(updated);
    Object.assign(fixture, updated);
    triggerHaptic();
    showAlert("Saved fixture position.", ALERT_TYPES.SUCCESS);
  } catch (err) {
    Object.assign(fixture, prevRect);
    showAlert(err.message || "Failed to save fixture position.", ALERT_TYPES.ERROR);
  } finally {
    state.savingShelvesCount = Math.max(0, state.savingShelvesCount - 1);
    syncSavingIndicator();
    if (mapCanvas) {
      mapCanvas.setFixtureSaving(fixtureId, false);
    }
    syncStoreDataToCanvas();
  }
}

async function handleAddFixtureSubmit(evt) {
  evt.preventDefault();
  const store = getActiveStore();
  const fixtureType = getEl("add-fixture-type").value;
  const label = getEl("add-fixture-label").value;
  const rotation = Number(getEl("add-fixture-rotation").value);
  const openSide = getEl("add-fixture-open-side").value;
  const x = parseSnappedInput(getEl("add-fixture-x").value);
  const y = parseSnappedInput(getEl("add-fixture-y").value);
  const width = parseSnappedInput(getEl("add-fixture-w").value);
  const height = parseSnappedInput(getEl("add-fixture-h").value);

  const err = validateFixtureForm({
    fixtureType,
    label,
    x,
    y,
    width,
    height,
    rotation,
    openSide,
    store,
  });
  if (err) {
    showAlert(err, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const created = await addFixture(store.supermarket_id, {
        fixture_type: fixtureType,
        label: label.trim(),
        rect: { x, y, width, height },
        rotation,
        open_side: openSide,
      });
      applyDemoStatusFromPayload(created);
      store.fixtures = [...(store.fixtures || []), created];
      state.selectedFixtureId = created.fixture_id;
      state.selectedShelfNumber = null;
      state.selectedShelfNumbers = [];
      closeModal("modal-add-fixture");
      getEl("form-add-fixture").reset();
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Added ${FIXTURE_LABELS[created.fixture_type] || "fixture"}.`, ALERT_TYPES.SUCCESS);
    } catch (apiErr) {
      showAlert(apiErr.message || "Could not add fixture.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleSaveFixtureSubmit(evt) {
  evt.preventDefault();
  if (!state.isEditMode) {
    showAlert("Switch to Edit Mode to modify fixtures.", ALERT_TYPES.WARNING);
    return;
  }
  const store = getActiveStore();
  const fixture = getSelectedFixture();
  if (!store || !fixture) {
    return;
  }

  const fixtureType = getEl("edit-fixture-type").value;
  const label = getEl("edit-fixture-label").value;
  const rotation = Number(getEl("edit-fixture-rotation").value);
  const openSide = getEl("edit-fixture-open-side").value;
  const x = parseSnappedInput(getEl("edit-fixture-x").value);
  const y = parseSnappedInput(getEl("edit-fixture-y").value);
  const width = parseSnappedInput(getEl("edit-fixture-w").value);
  const height = parseSnappedInput(getEl("edit-fixture-h").value);

  const err = validateFixtureForm({
    fixtureId: fixture.fixture_id,
    fixtureType,
    label,
    x,
    y,
    width,
    height,
    rotation,
    openSide,
    store,
  });
  if (err) {
    showAlert(err, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const updated = await updateFixture(store.supermarket_id, fixture.fixture_id, {
        fixture_type: fixtureType,
        label: label.trim(),
        rect: { x, y, width, height },
        rotation,
        open_side: openSide,
      });
      applyDemoStatusFromPayload(updated);
      Object.assign(fixture, updated);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert("Updated fixture.", ALERT_TYPES.SUCCESS);
    } catch (apiErr) {
      showAlert(apiErr.message || "Could not update fixture.", ALERT_TYPES.ERROR);
    }
  });
}

function handleDeleteFixtureClick() {
  if (!state.isEditMode) {
    showAlert("Switch to Edit Mode to delete fixtures.", ALERT_TYPES.WARNING);
    return;
  }
  const store = getActiveStore();
  const fixture = getSelectedFixture();
  if (!store || !fixture) {
    return;
  }
  openConfirmModal({
    title: "Delete Fixture?",
    message: `Delete ${FIXTURE_LABELS[fixture.fixture_type] || fixture.fixture_type} '${fixture.label || "Unnamed"}'?`,
    onConfirm: async () => {
      await withActionLock(async () => {
        try {
          const res = await deleteFixture(store.supermarket_id, fixture.fixture_id);
          applyDemoStatusFromPayload(res);
          store.fixtures = (store.fixtures || []).filter(
            (item) => item.fixture_id !== fixture.fixture_id
          );
          state.selectedFixtureId = null;
          syncStoreDataToCanvas();
          triggerHaptic();
          showAlert("Deleted fixture.", ALERT_TYPES.SUCCESS);
        } catch (err) {
          showAlert(err.message || "Could not delete fixture.", ALERT_TYPES.ERROR);
        }
      });
    },
  });
}

function renderTemplateSelectOptions() {
  const select = getEl("add-shelf-template-select");
  if (!select) {
    return;
  }
  select.textContent = "";
  const defaultOpt = document.createElement("option");
  defaultOpt.value = "";
  defaultOpt.textContent = "-- Custom / Smart Default --";
  select.appendChild(defaultOpt);
  for (const tpl of state.templates) {
    const opt = document.createElement("option");
    opt.value = tpl.template_id;
    opt.textContent = `${tpl.name} (${tpl.width}×${tpl.height}m · ${tpl.shape})`;
    select.appendChild(opt);
  }
}

function renderTemplatesModal() {
  const listEl = getEl("templates-list");
  const emptyEl = getEl("templates-empty");
  listEl.textContent = "";
  emptyEl.hidden = state.templates.length > 0;

  for (const tpl of state.templates) {
    const li = document.createElement("li");
    li.className = "product-card";
    const top = document.createElement("div");
    top.className = "product-card-top";
    const infoWrap = document.createElement("div");
    const nameEl = document.createElement("div");
    nameEl.className = "product-name";
    nameEl.textContent = tpl.name;
    const metaEl = document.createElement("div");
    metaEl.className = "product-meta";
    metaEl.textContent = `${tpl.width}m × ${tpl.height}m · ${tpl.shape} · ${tpl.shelf_type} · ${tpl.color}`;
    infoWrap.append(nameEl, metaEl);
    top.appendChild(infoWrap);

    const actions = document.createElement("div");
    actions.className = "product-card-actions";
    const applyBtn = document.createElement("button");
    applyBtn.type = "button";
    applyBtn.className = "btn btn-primary";
    applyBtn.textContent = "Place Shelf";
    applyBtn.addEventListener("click", () => applyTemplateToNewShelf(tpl));

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-danger";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", async () => {
      await withActionLock(async () => {
        try {
          const res = await deleteTemplate(tpl.template_id);
          applyDemoStatusFromPayload(res);
          state.templates = state.templates.filter((item) => item.template_id !== tpl.template_id);
          renderTemplateSelectOptions();
          renderTemplatesModal();
          showAlert(`Deleted template '${tpl.name}'.`, ALERT_TYPES.SUCCESS);
        } catch (err) {
          showAlert(err.message || "Could not delete template.", ALERT_TYPES.ERROR);
        }
      });
    });

    actions.append(applyBtn, delBtn);
    li.append(top, actions);
    listEl.appendChild(li);
  }
}

function applyTemplateToNewShelf(tpl) {
  const store = getActiveStore();
  if (!store) {
    showAlert("Select a supermarket first.", ALERT_TYPES.WARNING);
    return;
  }
  closeModal("modal-templates");
  getEl("add-shelf-number").value = String(suggestNextShelfNumber(store));
  getEl("add-shelf-label").value = tpl.name;
  getEl("add-shelf-shape").value = tpl.shape;
  getEl("add-shelf-type").value = tpl.shelf_type;
  getEl("add-shelf-icon").value = tpl.icon;
  renderColorSwatches("add-shelf-color-swatches", "add-shelf-color", tpl.color);
  getEl("add-shelf-w").value = String(tpl.width);
  getEl("add-shelf-h").value = String(tpl.height);
  const freeSpot = findNearestFreeShelfRect(store, {
    x: 0,
    y: 0,
    width: tpl.width,
    height: tpl.height,
  });
  if (freeSpot) {
    getEl("add-shelf-x").value = String(freeSpot.x);
    getEl("add-shelf-y").value = String(freeSpot.y);
  }
  openModal("modal-add-shelf");
}

async function handleSaveAsTemplateClick() {
  const shelf = getSelectedShelf();
  if (!shelf) {
    return;
  }
  const tplName = shelf.label.slice(0, TEXT_LIMITS.MAX_LABEL);
  const payload = {
    name: tplName,
    width: shelf.width,
    height: shelf.height,
    shape: shelf.shape || SHELF_SHAPES.RECTANGLE,
    shelf_type: shelf.shelf_type || SHELF_TYPES.STANDARD,
    color: shelf.color || SHELF_COLORS.EMERALD,
    icon: shelf.icon || SHELF_ICONS.BOX,
  };
  const err = validateTemplateForm({
    name: payload.name,
    width: payload.width,
    height: payload.height,
    shape: payload.shape,
    shelfType: payload.shelf_type,
    color: payload.color,
    icon: payload.icon,
  });
  if (err) {
    showAlert(err, ALERT_TYPES.WARNING);
    return;
  }
  await withActionLock(async () => {
    try {
      const created = await createTemplate(payload);
      applyDemoStatusFromPayload(created);
      state.templates = [...state.templates, created];
      renderTemplateSelectOptions();
      triggerHaptic();
      showAlert(`Saved template '${created.name}'.`, ALERT_TYPES.SUCCESS);
    } catch (apiErr) {
      showAlert(apiErr.message || "Could not save template.", ALERT_TYPES.ERROR);
    }
  });
}

async function applyBatchLayoutItems(store, items, successMessage) {
  const undoItems = items
    .map((item) => {
      const shelf = (store.shelves || []).find((s) => s.shelf_number === item.shelf_number);
      return shelf ? { shelfNumber: shelf.shelf_number, previous: captureShelfSnapshot(shelf) } : null;
    })
    .filter(Boolean);

  await withActionLock(async () => {
    try {
      const resp = await batchUpdateShelves(store.supermarket_id, items);
      applyDemoStatusFromPayload(resp);
      for (const updated of resp.shelves || []) {
        const target = (store.shelves || []).find(
          (item) => item.shelf_number === updated.shelf_number
        );
        if (target) {
          applyShelfResponse(target, updated);
        }
      }
      recordBatchLayoutUndo(store.supermarket_id, undoItems);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(successMessage, ALERT_TYPES.SUCCESS);
      showWarningsToastIfAny(resp.warnings);
    } catch (err) {
      showAlert(err.message || "Batch layout update failed.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleAlignAction(mode) {
  const store = getActiveStore();
  if (!store || !state.isEditMode) {
    return;
  }
  const result = computeAlignmentBatch(store, state.selectedShelfNumbers, mode);
  if (!result.ok) {
    showAlert(result.error, ALERT_TYPES.WARNING);
    return;
  }
  await applyBatchLayoutItems(
    store,
    result.items,
    `Aligned ${result.items.length} shelves.`
  );
}

async function handleAutoLayoutSubmit(evt) {
  evt.preventDefault();
  const store = getActiveStore();
  if (!store || !state.isEditMode) {
    return;
  }
  const minGap = Number(getEl("auto-layout-min-gap").value);
  const maxGap = Number(getEl("auto-layout-max-gap").value);
  const result = computeAutoLayoutBatch(store, minGap, maxGap);
  if (!result.ok) {
    showAlert(result.error, ALERT_TYPES.WARNING);
    return;
  }
  closeModal("modal-auto-layout");
  await applyBatchLayoutItems(
    store,
    result.items,
    `Auto-arranged ${result.items.length} shelves (${result.gapUsed}m aisles).`
  );
}

async function handleCloneStoreSubmit(evt) {
  evt.preventDefault();
  const store = getActiveStore();
  if (!store) {
    return;
  }
  const name = getEl("clone-store-name").value;
  const location = getEl("clone-store-location").value;
  const includeProducts = getEl("clone-include-products").checked;
  const err = validateCloneForm({ name, location });
  if (err) {
    showAlert(err, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const cloned = await cloneStore(store.supermarket_id, {
        name: name.trim(),
        location: location.trim(),
        include_products: includeProducts,
      });
      applyDemoStatusFromPayload(cloned);
      state.stores.push(cloned);
      closeModal("modal-clone-store");
      getEl("form-clone-store").reset();
      selectActiveStore(cloned.supermarket_id);
      triggerHaptic();
      showAlert(`Cloned store as '${cloned.name}'.`, ALERT_TYPES.SUCCESS);
    } catch (apiErr) {
      showAlert(apiErr.message || "Could not clone store.", ALERT_TYPES.ERROR);
    }
  });
}

async function refreshExportPreview() {
  const store = getActiveStore();
  if (!store || !mapCanvas) {
    return;
  }
  const includeDimensions = getEl("export-include-dims").checked;
  try {
    const dataUrl = await composeStoreExportPng({
      mapCanvas,
      store,
      theme: state.theme,
      includeDimensions,
    });
    const imgEl = getEl("export-preview-img");
    const dlLink = getEl("btn-download-png");
    imgEl.src = dataUrl;
    dlLink.href = dataUrl;
    const slug = store.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    dlLink.download = `${slug || "store"}-floor-map.png`;
  } catch (err) {
    showAlert(err.message || "Could not generate PNG preview.", ALERT_TYPES.ERROR);
  }
}

function handleNudgeKey(evt) {
  if (
    !state.isEditMode ||
    state.isActionLocked ||
    state.selectedShelfNumber === null ||
    state.selectedShelfNumbers.length !== 1
  ) {
    return false;
  }
  const step = evt.shiftKey
    ? CANVAS_CONFIG.NUDGE_FINE_STEP_M
    : RUNTIME_CONFIG.grid_snap_step_m;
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
    renderDragHud({
      shelfNumber: shelf.shelf_number,
      rect: nextRect,
      isValid: false,
      error: err,
    });
    showAlert(err, ALERT_TYPES.WARNING);
    return true;
  }

  Object.assign(shelf, nextRect);
  renderDragHud({
    shelfNumber: shelf.shelf_number,
    rect: nextRect,
    isValid: true,
  });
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
      applyShelfResponse(shelf, updated);
      recordLayoutUndo(targetStoreId, targetShelfNumber, origin);
      renderInspector();
      triggerHaptic();
    } catch (saveErr) {
      Object.assign(shelf, {
        x: origin.x,
        y: origin.y,
        width: origin.width,
        height: origin.height,
      });
      syncStoreDataToCanvas();
      showAlert(
        saveErr.message || "Could not save nudged shelf position.",
        ALERT_TYPES.ERROR,
      );
    }
  }, UI_TIMERS.NUDGE_COMMIT_DEBOUNCE_MS);
  return true;
}

function promptForceDeleteShelf(store, shelfNumber) {
  openConfirmModal({
    title: `Delete Non-Empty Shelf #${shelfNumber}?`,
    message:
      "Remove products before deleting this shelf, or confirm to delete the shelf and all its products.",
    onConfirm: () => executeShelfDelete(store, shelfNumber, true),
  });
}

async function executeShelfDelete(store, shelfNumber, force) {
  await withActionLock(async () => {
    try {
      const result = await deleteShelf(
        store.supermarket_id,
        shelfNumber,
        force,
      );
      applyDemoStatusFromPayload(result);
      store.shelves = (store.shelves || []).filter(
        (item) => item.shelf_number !== shelfNumber,
      );
      state.selectedShelfNumber = null;
      state.selectedShelfNumbers = [];
      state.selectedProductId = null;
      clearLayoutUndoIfStale(store.supermarket_id, shelfNumber);
      syncStoreDataToCanvas();
      triggerHaptic();
      showAlert(`Deleted Shelf #${shelfNumber}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      if (
        !force &&
        err.status === HTTP_STATUS.CONFLICT &&
        err.code === ERROR_CODES.CONFLICT
      ) {
        promptForceDeleteShelf(store, shelfNumber);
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
    promptForceDeleteShelf(store, shelf.shelf_number);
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
    ALERT_TYPES.INFO,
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
    ALERT_TYPES.INFO,
  );
}

function suggestNextShelfNumber(store) {
  const minNum = RUNTIME_CONFIG.shelf_limits.min_number;
  if (!store || !store.shelves || store.shelves.length === 0) {
    return minNum;
  }
  const maxNum = store.shelves.reduce(
    (acc, item) => Math.max(acc, item.shelf_number),
    0,
  );
  return Math.min(RUNTIME_CONFIG.shelf_limits.max_number, maxNum + 1);
}

function bindTopBarEvents() {
  getEl("btn-alert-close").addEventListener("click", hideAlert);
  getEl("btn-theme-toggle").addEventListener("click", () => {
    const nextTheme =
      state.theme === THEME_MODES.DARK ? THEME_MODES.LIGHT : THEME_MODES.DARK;
    triggerHaptic();
    applyTheme(nextTheme, { persist: true });
  });
  getEl("store-switcher").addEventListener("change", (evt) => {
    selectActiveStore(evt.target.value || null);
  });
  getEl("btn-new-store").addEventListener("click", () => {
    openModal("modal-new-store");
  });
  getEl("btn-clone-store").addEventListener("click", () => {
    const store = getActiveStore();
    if (!store) {
      showAlert("Select a supermarket first.", ALERT_TYPES.WARNING);
      return;
    }
    getEl("clone-store-name").value = `${store.name} (Copy)`.slice(0, TEXT_LIMITS.MAX_NAME);
    getEl("clone-store-location").value = store.location;
    getEl("clone-include-products").checked = true;
    openModal("modal-clone-store");
  });
  getEl("btn-export-png").addEventListener("click", async () => {
    const store = getActiveStore();
    if (!store) {
      showAlert("Select a supermarket first.", ALERT_TYPES.WARNING);
      return;
    }
    getEl("export-include-dims").checked = state.showDimensions;
    openModal("modal-export-png");
    await refreshExportPreview();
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
          showAlert(
            err.message || "Could not start demo session.",
            ALERT_TYPES.ERROR,
          );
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
    if (getDemoRemainingSeconds() <= 0) {
      showDemoExpiredPrompt();
      return;
    }
    if (state.demoStatus.remaining_edits <= 0) {
      showDemoEditLimitPrompt();
      return;
    }
    showAlert(
      `Demo session active: ${state.demoStatus.remaining_edits} edits remaining.`,
      ALERT_TYPES.INFO,
    );
  });
}

function bindSearchAndFloorEvents() {
  getEl("tab-btn-products").addEventListener("click", () =>
    setDrawerTab(DRAWER_TABS.PRODUCTS),
  );
  getEl("tab-btn-layout").addEventListener("click", () =>
    setDrawerTab(DRAWER_TABS.LAYOUT),
  );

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
  getEl("btn-dims-toggle").addEventListener("click", () => {
    state.showDimensions = !state.showDimensions;
    if (mapCanvas) {
      mapCanvas.setShowDimensions(state.showDimensions);
    }
    triggerHaptic();
    renderModeControls();
  });
  getEl("btn-multi-select").addEventListener("click", () => {
    state.isMultiSelectMode = !state.isMultiSelectMode;
    if (mapCanvas) {
      mapCanvas.setMultiSelectMode(state.isMultiSelectMode);
    }
    triggerHaptic();
    renderModeControls();
  });
  getEl("btn-brush-mode").addEventListener("click", () => {
    state.isBrushEnabled = !state.isBrushEnabled;
    triggerHaptic();
    renderModeControls();
    showAlert(
      state.isBrushEnabled
        ? "Brush mode on: new shelves reuse your last selected style."
        : "Brush mode off: new shelves use smart type defaults.",
      ALERT_TYPES.INFO
    );
  });
  getEl("btn-clear-multi-select").addEventListener("click", () => {
    selectMultipleShelvesOnMap([]);
  });
  document.querySelectorAll("[data-align]").forEach((btn) => {
    btn.addEventListener("click", () => handleAlignAction(btn.getAttribute("data-align")));
  });
  getEl("btn-add-fixture").addEventListener("click", () => {
    const store = getActiveStore();
    if (!store || !state.isEditMode) {
      showAlert("Switch to Edit Mode to add fixtures.", ALERT_TYPES.WARNING);
      return;
    }
    openModal("modal-add-fixture");
  });
  getEl("btn-templates-open").addEventListener("click", () => {
    renderTemplatesModal();
    openModal("modal-templates");
  });
  getEl("btn-auto-layout-open").addEventListener("click", () => {
    if (!getActiveStore() || !state.isEditMode) {
      showAlert("Switch to Edit Mode to run Auto-Layout.", ALERT_TYPES.WARNING);
      return;
    }
    openModal("modal-auto-layout");
  });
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
    getEl("add-shelf-template-select").value = "";
    if (state.isBrushEnabled) {
      getEl("add-shelf-shape").value = state.activeBrush.shape;
      getEl("add-shelf-type").value = state.activeBrush.shelf_type;
      getEl("add-shelf-icon").value = state.activeBrush.icon;
      renderColorSwatches("add-shelf-color-swatches", "add-shelf-color", state.activeBrush.color);
    } else {
      const defaults = getShelfSmartDefaults(SHELF_TYPES.STANDARD, store.shelves || []);
      getEl("add-shelf-shape").value = SHELF_SHAPES.RECTANGLE;
      getEl("add-shelf-type").value = SHELF_TYPES.STANDARD;
      getEl("add-shelf-icon").value = defaults.icon;
      renderColorSwatches("add-shelf-color-swatches", "add-shelf-color", defaults.color);
    }
    openModal("modal-add-shelf");
  });
  getEl("btn-zoom-reset").addEventListener("click", () => mapCanvas && mapCanvas.resetZoom());
  getEl("btn-zoom-in").addEventListener(
    "click",
    () => mapCanvas && mapCanvas.zoomBy(CANVAS_CONFIG.ZOOM_STEP_FACTOR),
  );
  getEl("btn-zoom-out").addEventListener(
    "click",
    () => mapCanvas && mapCanvas.zoomBy(1 / CANVAS_CONFIG.ZOOM_STEP_FACTOR),
  );
  getEl("btn-inspector-close").addEventListener("click", () =>
    selectShelfOnMap(null),
  );
}

function bindFormAndModalEvents() {
  getEl("form-new-store").addEventListener("submit", handleCreateStoreSubmit);
  getEl("form-add-shelf").addEventListener("submit", handleAddShelfSubmit);
  getEl("add-shelf-type").addEventListener("change", (evt) => {
    if (state.isBrushEnabled) {
      return;
    }
    const store = getActiveStore();
    const defaults = getShelfSmartDefaults(evt.target.value, store?.shelves || []);
    getEl("add-shelf-icon").value = defaults.icon;
    renderColorSwatches("add-shelf-color-swatches", "add-shelf-color", defaults.color);
  });
  getEl("add-shelf-template-select").addEventListener("change", (evt) => {
    const tpl = state.templates.find((item) => item.template_id === evt.target.value);
    if (!tpl) {
      return;
    }
    getEl("add-shelf-label").value = tpl.name;
    getEl("add-shelf-shape").value = tpl.shape;
    getEl("add-shelf-type").value = tpl.shelf_type;
    getEl("add-shelf-icon").value = tpl.icon;
    renderColorSwatches("add-shelf-color-swatches", "add-shelf-color", tpl.color);
    getEl("add-shelf-w").value = String(tpl.width);
    getEl("add-shelf-h").value = String(tpl.height);
  });
  getEl("form-product").addEventListener("submit", handleProductSubmit);
  getEl("shelf-edit-form").addEventListener("submit", handleSaveInspectorSubmit);
  getEl("btn-rotate-shelf").addEventListener("click", handleRotateShelfClick);
  getEl("btn-duplicate-shelf").addEventListener("click", handleDuplicateShelfClick);
  getEl("btn-save-as-template").addEventListener("click", handleSaveAsTemplateClick);
  getEl("btn-delete-shelf").addEventListener("click", handleDeleteShelfClick);
  getEl("form-add-fixture").addEventListener("submit", handleAddFixtureSubmit);
  getEl("fixture-edit-form").addEventListener("submit", handleSaveFixtureSubmit);
  getEl("btn-delete-fixture").addEventListener("click", handleDeleteFixtureClick);
  getEl("form-auto-layout").addEventListener("submit", handleAutoLayoutSubmit);
  getEl("form-clone-store").addEventListener("submit", handleCloneStoreSubmit);
  getEl("export-include-dims").addEventListener("change", refreshExportPreview);
  getEl("form-login").addEventListener("submit", handleLoginSubmit);

  document.querySelectorAll(".pos-slot-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setModalProductPosition(
        Number(btn.getAttribute("data-pos-x")),
        Number(btn.getAttribute("data-pos-y")),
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
  document.addEventListener("keydown", (evt) => {
    handleModalFocusTrap(evt);

    const activeModal = getVisibleModal();
    if (evt.key === "Escape") {
      if (activeModal) {
        closeModal(activeModal.id);
        return;
      }
      if (searchController && searchController.isResultsVisible()) {
        searchController.hideResults();
        return;
      }
      if (
        state.selectedShelfNumber !== null ||
        state.selectedShelfNumbers.length > 0 ||
        state.selectedFixtureId !== null
      ) {
        selectShelfOnMap(null);
      }
      return;
    }

    if (activeModal) {
      return;
    }
    const tag =
      evt.target && evt.target.tagName ? evt.target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "textarea" || tag === "select") {
      return;
    }

    if (
      (evt.ctrlKey || evt.metaKey) &&
      !evt.shiftKey &&
      evt.key.toLowerCase() === "z"
    ) {
      evt.preventDefault();
      handleUndoLayout();
      return;
    }

    if (evt.key === "Delete" && state.isEditMode) {
      if (state.selectedShelfNumber !== null && state.selectedShelfNumbers.length <= 1) {
        evt.preventDefault();
        handleDeleteShelfClick();
        return;
      }
      if (state.selectedFixtureId !== null) {
        evt.preventDefault();
        handleDeleteFixtureClick();
        return;
      }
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
        applyTheme(evt.matches ? THEME_MODES.DARK : THEME_MODES.LIGHT, {
          persist: false,
        });
      }
    });
  }
  initControllers();
  bindDomEvents();
  setApiLifecycleHandlers({
    onDemoExpired: () => {
      closeAllModals();
      showDemoExpiredPrompt();
    },
    onDemoLimitReached: () => {
      closeAllModals();
      if (state.demoStatus) {
        state.demoStatus.remaining_edits = 0;
        renderTopBarStatus();
      }
      showDemoEditLimitPrompt();
    },
    onUnauthorized: async () => {
      closeAllModals();
      state.user = null;
      renderTopBarStatus();
      showAlert(
        "Session expired. Switched back to demo mode.",
        ALERT_TYPES.WARNING,
      );
      try {
        await ensureDemoSession();
      } catch (err) {
        showAlert(
          err.message || "Failed to start demo session.",
          ALERT_TYPES.ERROR,
        );
      }
    },
  });

  try {
    const serverConfig = await fetchConfig();
    applyServerConfig(serverConfig);
  } catch {
    showAlert(
      "Using fallback config; backend /config could not be loaded.",
      ALERT_TYPES.WARNING,
    );
  }
  applyInputConstraintsFromConfig();

  try {
    mapCanvas = new StoreMapCanvas(getEl("map-stage-container"), {
        theme: state.theme,
        onSelectShelf: (shelfNumber) => {
            const nextTab = state.isEditMode ? DRAWER_TABS.LAYOUT : DRAWER_TABS.PRODUCTS;
            selectShelfOnMap(shelfNumber, { tab: shelfNumber === null ? null : nextTab });
        },
        onSelectShelves: (shelfNumbers) => {
            selectMultipleShelvesOnMap(shelfNumbers);
        },
        onSelectFixture: (fixtureId) => {
            selectFixtureOnMap(fixtureId);
        },
        onOpenShelfProducts: (shelfNumber) => {
            triggerHaptic();
            selectShelfOnMap(shelfNumber, { tab: DRAWER_TABS.PRODUCTS, focusDrawer: true });
        },
        onCommitShelfRect: handleShelfCommitRect,
        onCommitFixtureRect: handleFixtureCommitRect,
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
    demoTickTimer = window.setInterval(
      renderTopBarStatus,
      UI_TIMERS.DEMO_TICK_INTERVAL_MS,
    );
  }
}

document.addEventListener("DOMContentLoaded", bootApp);
