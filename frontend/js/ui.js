/** Application UI controller, state sync, and modal handlers. */

import {
  addShelf,
  createDemoSession,
  createStore,
  deleteDemoSession,
  deleteShelf,
  fetchConfig,
  fetchCurrentUser,
  getAuthToken,
  getDemoSessionId,
  getSavedStoreId,
  listStores,
  loginManager,
  setApiLifecycleHandlers,
  setAuthToken,
  setDemoSessionId,
  setSavedStoreId,
  updateShelf,
} from "./api.js";
import { StoreMapCanvas } from "./canvas.js";
import {
  ALERT_TYPES,
  CANVAS_CONFIG,
  ERROR_CODES,
  RUNTIME_CONFIG,
  UI_TIMERS,
  applyServerConfig,
} from "./constants.js";
import {
  formatDurationShort,
  hideAlert,
  setLoading,
  showAlert,
  snapToGrid,
  validateLoginForm,
  validateShelfForm,
  validateShelfInStore,
  validateStoreForm,
} from "./helpers.js";

const state = {
  isDemo: true,
  user: null,
  demoStatus: null,
  demoExpiresAtMs: null,
  stores: [],
  activeStoreId: null,
  selectedShelfNumber: null,
  isEditMode: false,
  isActionLocked: false,
  savingShelvesCount: 0,
  confirmCallback: null,
};

let mapCanvas = null;
let demoTickTimer = null;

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

function updateDemoStatus(demoStatus) {
  if (!demoStatus) {
    return;
  }
  state.demoStatus = demoStatus;
  state.demoExpiresAtMs = Date.now() + Math.max(0, demoStatus.expires_in_seconds) * 1000;
  renderTopBarStatus();
}

function renderTopBarStatus() {
  const authBtn = getEl("btn-auth-action");
  const userBadge = getEl("user-badge");
  const demoBadge = getEl("demo-badge");

  if (state.user) {
    authBtn.textContent = "Sign Out";
    userBadge.textContent = `${state.user.username} (${state.user.role})`;
    userBadge.hidden = false;
    demoBadge.hidden = true;
    return;
  }

  authBtn.textContent = "Sign In";
  userBadge.hidden = true;
  if (!state.demoStatus) {
    demoBadge.hidden = true;
    return;
  }

  const remainingSeconds =
    state.demoExpiresAtMs === null
      ? state.demoStatus.expires_in_seconds
      : Math.max(0, Math.floor((state.demoExpiresAtMs - Date.now()) / 1000));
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
      ? "No shelves yet. Tap '+ Add Shelf' below to place your first shelf."
      : "No shelves yet. Switch to Edit Mode below to add shelves.";
    emptyBox.hidden = false;
    return;
  }
  emptyBox.hidden = true;
}

function renderModeControls() {
  const modeBtn = getEl("btn-mode-toggle");
  const addShelfBtn = getEl("btn-add-shelf");
  modeBtn.textContent = state.isEditMode ? "Edit Mode" : "View Mode";
  modeBtn.classList.toggle("is-editing", state.isEditMode);
  addShelfBtn.disabled = state.isActionLocked || !getActiveStore();
}

function renderInspector() {
  const panel = getEl("shelf-inspector");
  const shelf = getSelectedShelf();
  if (!shelf) {
    panel.hidden = true;
    return;
  }

  panel.hidden = false;
  getEl("inspector-title").textContent = `Shelf #${shelf.shelf_number}`;
  getEl("edit-shelf-label").value = shelf.label;
  getEl("edit-shelf-x").value = String(shelf.x);
  getEl("edit-shelf-y").value = String(shelf.y);
  getEl("edit-shelf-w").value = String(shelf.width);
  getEl("edit-shelf-h").value = String(shelf.height);

  const canEdit = state.isEditMode && !state.isActionLocked;
  getEl("edit-shelf-label").disabled = !canEdit;
  getEl("edit-shelf-x").disabled = !canEdit;
  getEl("edit-shelf-y").disabled = !canEdit;
  getEl("edit-shelf-w").disabled = !canEdit;
  getEl("edit-shelf-h").disabled = !canEdit;
  getEl("btn-save-shelf").disabled = !canEdit;
  getEl("btn-delete-shelf").disabled = !canEdit;
  getEl("inspector-readonly-hint").hidden = state.isEditMode;
}

function syncSavingIndicator() {
  getEl("map-saving-pill").hidden = state.savingShelvesCount <= 0;
}

function selectActiveStore(storeId) {
  state.activeStoreId = storeId;
  state.selectedShelfNumber = null;
  setSavedStoreId(storeId);
  renderStoreSwitcher();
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
    mapCanvas.setStore(active);
    mapCanvas.setEditMode(state.isEditMode);
    if (state.selectedShelfNumber !== null) {
      mapCanvas.selectShelf(state.selectedShelfNumber);
    }
  }
  renderStoreSwitcher();
  renderEmptyMapHint();
  renderModeControls();
  renderInspector();
}

function openModal(modalId) {
  const modal = getEl(modalId);
  if (!modal) {
    return;
  }
  modal.hidden = false;
  const firstInput = modal.querySelector("input, button");
  if (firstInput) {
    firstInput.focus();
  }
}

function closeModal(modalId) {
  const modal = getEl(modalId);
  if (modal) {
    modal.hidden = true;
  }
}

function closeAllModals() {
  document.querySelectorAll(".modal-backdrop").forEach((modal) => {
    modal.hidden = true;
  });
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
    getEl("btn-new-store"),
    getEl("btn-auth-action"),
    getEl("btn-add-shelf"),
    getEl("btn-submit-store"),
    getEl("btn-submit-shelf"),
    getEl("btn-submit-login"),
    getEl("btn-save-shelf"),
    getEl("btn-delete-shelf"),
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
  state.isDemo = true;
  state.user = null;
  const existingId = getDemoSessionId();
  if (existingId) {
    try {
      await loadStoresAndRender();
      return;
    } catch (err) {
      if (err.code !== ERROR_CODES.DEMO_EXPIRED && err.status !== 410) {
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
      state.isDemo = false;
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
    });
    if (updated.demo_status) {
      updateDemoStatus(updated.demo_status);
    }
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

async function handleCreateStoreSubmit(evt) {
  evt.preventDefault();
  const name = getEl("new-store-name").value;
  const location = getEl("new-store-location").value;
  const width = snapToGrid(Number(getEl("new-store-width").value));
  const height = snapToGrid(Number(getEl("new-store-height").value));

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
      showAlert(`Created '${created.name}'.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not create supermarket.", ALERT_TYPES.ERROR);
    }
  });
}

async function handleAddShelfSubmit(evt) {
  evt.preventDefault();
  const store = getActiveStore();
  const shelfNumber = Number(getEl("add-shelf-number").value);
  const label = getEl("add-shelf-label").value;
  const x = snapToGrid(Number(getEl("add-shelf-x").value));
  const y = snapToGrid(Number(getEl("add-shelf-y").value));
  const width = snapToGrid(Number(getEl("add-shelf-w").value));
  const height = snapToGrid(Number(getEl("add-shelf-h").value));

  const validationError = validateShelfForm({
    shelfNumber,
    label,
    x,
    y,
    width,
    height,
    store,
  });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const created = await addShelf(store.supermarket_id, {
        shelf_number: shelfNumber,
        label: label.trim(),
        rect: { x, y, width, height },
      });
      if (created.demo_status) {
        updateDemoStatus(created.demo_status);
      }
      store.shelves = [...(store.shelves || []), created];
      state.selectedShelfNumber = created.shelf_number;
      closeModal("modal-add-shelf");
      getEl("form-add-shelf").reset();
      syncStoreDataToCanvas();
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
  const x = snapToGrid(Number(getEl("edit-shelf-x").value));
  const y = snapToGrid(Number(getEl("edit-shelf-y").value));
  const width = snapToGrid(Number(getEl("edit-shelf-w").value));
  const height = snapToGrid(Number(getEl("edit-shelf-h").value));

  const validationError = validateShelfForm({
    shelfNumber: shelf.shelf_number,
    label,
    x,
    y,
    width,
    height,
    store,
  });
  if (validationError) {
    showAlert(validationError, ALERT_TYPES.WARNING);
    return;
  }

  await withActionLock(async () => {
    try {
      const updated = await updateShelf(store.supermarket_id, shelf.shelf_number, {
        label: label.trim(),
        rect: { x, y, width, height },
      });
      Object.assign(shelf, {
        label: updated.label,
        x: updated.x,
        y: updated.y,
        width: updated.width,
        height: updated.height,
      });
      if (updated.demo_status) {
        updateDemoStatus(updated.demo_status);
      }
      syncStoreDataToCanvas();
      showAlert(`Updated Shelf #${shelf.shelf_number}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      showAlert(err.message || "Could not update shelf.", ALERT_TYPES.ERROR);
    }
  });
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
      syncStoreDataToCanvas();
      showAlert(`Deleted Shelf #${shelfNumber}.`, ALERT_TYPES.SUCCESS);
    } catch (err) {
      if (!force && err.status === 409 && err.code === ERROR_CODES.CONFLICT) {
        openConfirmModal({
          title: `Delete Non-Empty Shelf #${shelfNumber}?`,
          message: "This shelf still contains products. Delete the shelf and its products anyway?",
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
  executeShelfDelete(store, shelf.shelf_number, false);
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
      state.isDemo = false;
      state.user = result.user;
      state.demoStatus = null;
      if (oldDemoId) {
        deleteDemoSession().catch(() => {});
      }
      closeAllModals();
      getEl("form-login").reset();
      renderTopBarStatus();
      await loadStoresAndRender();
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
      state.isDemo = true;
      state.user = null;
      updateDemoStatus(created.demo_status);
      closeAllModals();
      await loadStoresAndRender();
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
  renderModeControls();
  renderEmptyMapHint();
  renderInspector();
}

function suggestNextShelfNumber(store) {
  if (!store || !store.shelves || store.shelves.length === 0) {
    return 1;
  }
  const maxNum = store.shelves.reduce((acc, item) => Math.max(acc, item.shelf_number), 0);
  return Math.min(RUNTIME_CONFIG.shelf_limits.max_number, maxNum + 1);
}

function bindDomEvents() {
  getEl("btn-alert-close").addEventListener("click", hideAlert);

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
      await withActionLock(() => ensureDemoSession());
      showAlert("Signed out. Returned to demo mode.", ALERT_TYPES.INFO);
      return;
    }
    openModal("modal-login");
  });

  getEl("demo-badge").addEventListener("click", () => {
    if (!state.demoStatus) {
      return;
    }
    if (state.demoStatus.remaining_edits <= 0) {
      showDemoLimitModal({
        title: "Demo Edit Limit Reached",
        message: "You have used all 25 demo edits. Restart the demo or sign in as a manager.",
      });
      return;
    }
    showAlert(
      `Demo session active: ${state.demoStatus.remaining_edits} edits remaining.`,
      ALERT_TYPES.INFO
    );
  });

  getEl("btn-mode-toggle").addEventListener("click", toggleEditMode);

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

  getEl("btn-zoom-reset").addEventListener("click", () => {
    if (mapCanvas) {
      mapCanvas.resetZoom();
    }
  });
  getEl("btn-zoom-in").addEventListener("click", () => {
    if (mapCanvas) {
      mapCanvas.zoomBy(CANVAS_CONFIG.ZOOM_STEP_FACTOR);
    }
  });
  getEl("btn-zoom-out").addEventListener("click", () => {
    if (mapCanvas) {
      mapCanvas.zoomBy(1 / CANVAS_CONFIG.ZOOM_STEP_FACTOR);
    }
  });

  getEl("btn-inspector-close").addEventListener("click", () => {
    state.selectedShelfNumber = null;
    if (mapCanvas) {
      mapCanvas.selectShelf(null);
    }
    renderInspector();
  });

  getEl("form-new-store").addEventListener("submit", handleCreateStoreSubmit);
  getEl("form-add-shelf").addEventListener("submit", handleAddShelfSubmit);
  getEl("shelf-edit-form").addEventListener("submit", handleSaveInspectorSubmit);
  getEl("btn-delete-shelf").addEventListener("click", handleDeleteShelfClick);
  getEl("form-login").addEventListener("submit", handleLoginSubmit);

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

  document.addEventListener("keydown", (evt) => {
    const tag = evt.target && evt.target.tagName ? evt.target.tagName.toLowerCase() : "";
    const isTyping = tag === "input" || tag === "textarea" || tag === "select";
    if (evt.key === "Escape") {
      closeAllModals();
      return;
    }
    if (isTyping) {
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

async function bootApp() {
  bindDomEvents();
  setApiLifecycleHandlers({
    onDemoExpired: () => {
      showDemoLimitModal({
        title: "Demo Session Expired",
        message: "Your temporary demo session expired. Start a new demo or sign in as a manager.",
      });
    },
    onDemoLimitReached: () => {
      if (state.demoStatus) {
        state.demoStatus.remaining_edits = 0;
        renderTopBarStatus();
      }
      showDemoLimitModal({
        title: "Demo Edit Limit Reached",
        message: "You reached the 25-edit demo limit. Restart the demo or sign in to continue.",
      });
    },
    onUnauthorized: async () => {
      state.user = null;
      showAlert("Session expired. Switched back to demo mode.", ALERT_TYPES.WARNING);
      await ensureDemoSession();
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
      onSelectShelf: (shelfNumber) => {
        state.selectedShelfNumber = shelfNumber;
        if (mapCanvas) {
          mapCanvas.selectShelf(shelfNumber);
        }
        renderInspector();
      },
      onCommitShelfRect: handleShelfCommitRect,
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