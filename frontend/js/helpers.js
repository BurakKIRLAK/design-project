/** Shared frontend formatting, DOM, and validation helpers. */

import {
  ALERT_TYPES,
  EXPIRY_STATUS,
  FLOAT_TOLERANCE,
  GRID_SNAP_SCALE,
  MS_PER_DAY,
  PRODUCT_POS_LIMITS,
  RUNTIME_CONFIG,
  TEXT_LIMITS,
  TIME_UNITS,
  UI_TIMERS,
} from "./constants.js";

const ISO_DATE_REGEX = /^(\d{4})-(\d{2})-(\d{2})$/;
const BARCODE_REGEX = /^\d+$/;
let alertHideTimer = null;

/** Format date input as strict YYYY-MM-DD. */
export function formatDate(input) {
  if (typeof input === "string" && /^\d{4}-\d{2}-\d{2}$/.test(input.trim())) {
    return input.trim();
  }
  const parsed = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(parsed.getTime())) {
    return "";
  }
  const year = String(parsed.getFullYear());
  const month = String(parsed.getMonth() + 1).padStart(TIME_UNITS.DATE_PAD_WIDTH, "0");
  const day = String(parsed.getDate()).padStart(TIME_UNITS.DATE_PAD_WIDTH, "0");
  return `${year}-${month}-${day}`;
}

/** Format remaining TTL seconds for badge. */
export function formatDurationShort(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  if (safe < TIME_UNITS.SECONDS_PER_MINUTE) {
    return "<1m";
  }
  const hours = Math.floor(safe / TIME_UNITS.SECONDS_PER_HOUR);
  const minutes = Math.floor(
    (safe % TIME_UNITS.SECONDS_PER_HOUR) / TIME_UNITS.SECONDS_PER_MINUTE
  );
  if (hours > 0 && minutes === 0) {
    return `${hours}h`;
  }
  if (hours > 0) {
    return `${hours}h ${minutes}m`;
  }
  return `${minutes}m`;
}

/** Clamp numeric value within inclusive range. */
export function clamp(value, minVal, maxVal) {
  return Math.min(maxVal, Math.max(minVal, value));
}

/** Snap coordinate value to grid step. */
export function snapToGrid(value, step = RUNTIME_CONFIG.grid_snap_step_m) {
  if (!(step > 0)) {
    return value;
  }
  return Math.round(Math.round(value / step) * step * GRID_SNAP_SCALE) / GRID_SNAP_SCALE;
}

/** Trigger optional light vibration on supported devices. */
export function triggerHaptic(durationMs = UI_TIMERS.HAPTIC_TAP_MS) {
  if (typeof navigator !== "undefined" && typeof navigator.vibrate === "function") {
    navigator.vibrate(durationMs);
  }
}

/** Clamp and round relative shelf coordinate [0..1]. */
export function formatPosCoord(rawValue) {
  const num = Number(rawValue);
  if (!Number.isFinite(num)) {
    return PRODUCT_POS_LIMITS.DEFAULT_X;
  }
  const clamped = clamp(num, PRODUCT_POS_LIMITS.MIN, PRODUCT_POS_LIMITS.MAX);
  return Math.round(clamped * PRODUCT_POS_LIMITS.PRECISION_SCALE) / PRODUCT_POS_LIMITS.PRECISION_SCALE;
}

/** Return normalized relative coordinates for a product. */
export function getProductCoords(product) {
  return {
    posX: formatPosCoord(product?.pos_x ?? PRODUCT_POS_LIMITS.DEFAULT_X),
    posY: formatPosCoord(product?.pos_y ?? PRODUCT_POS_LIMITS.DEFAULT_Y),
  };
}

/** Return true when pos_y is in front row. */
export function isFrontRow(posY) {
  const safeY = Number.isFinite(Number(posY)) ? Number(posY) : PRODUCT_POS_LIMITS.DEFAULT_Y;
  return safeY >= PRODUCT_POS_LIMITS.FRONT_ROW_THRESHOLD;
}

/** Return Front or Back label for pos_y. */
export function getProductRowLabel(posY) {
  return isFrontRow(posY) ? "Front" : "Back";
}

/** Return human-readable shelf slot label. */
export function getProductSlotLabel(posX, posY) {
  const safeX = Number.isFinite(Number(posX)) ? Number(posX) : PRODUCT_POS_LIMITS.DEFAULT_X;
  const rowLabel = getProductRowLabel(posY);
  let colLabel = "Center";
  if (safeX < PRODUCT_POS_LIMITS.SLOT_LEFT_BOUND) {
    colLabel = "Left";
  } else if (safeX > PRODUCT_POS_LIMITS.SLOT_RIGHT_BOUND) {
    colLabel = "Right";
  }
  return `${rowLabel} · ${colLabel}`;
}

function parseStrictIsoUtcMs(rawDate) {
  if (typeof rawDate !== "string") {
    return null;
  }
  const match = ISO_DATE_REGEX.exec(rawDate.trim());
  if (!match) {
    return null;
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const utcDate = new Date(Date.UTC(year, month - 1, day));
  if (
    utcDate.getUTCFullYear() !== year ||
    utcDate.getUTCMonth() !== month - 1 ||
    utcDate.getUTCDate() !== day
  ) {
    return null;
  }
  return utcDate.getTime();
}

/** Calculate product expiry status using shared config days. */
export function getProductExpiryInfo(
  expirationDateStr,
  warningDays = RUNTIME_CONFIG.expiry_warning_days,
  referenceDate = new Date()
) {
  const expUtcMs = parseStrictIsoUtcMs(expirationDateStr);
  if (expUtcMs === null) {
    return { status: EXPIRY_STATUS.OK, daysRemaining: null, label: "Unknown date" };
  }
  const refUtcMs = Date.UTC(
    referenceDate.getFullYear(),
    referenceDate.getMonth(),
    referenceDate.getDate()
  );
  const daysRemaining = Math.round((expUtcMs - refUtcMs) / MS_PER_DAY);

  if (daysRemaining < 0) {
    const overdue = Math.abs(daysRemaining);
    return {
      status: EXPIRY_STATUS.EXPIRED,
      daysRemaining,
      label: `Expired ${overdue}d ago`,
    };
  }
  if (daysRemaining === 0) {
    return { status: EXPIRY_STATUS.SOON, daysRemaining, label: "Expires today" };
  }
  if (daysRemaining <= warningDays) {
    return {
      status: EXPIRY_STATUS.SOON,
      daysRemaining,
      label: `Expires in ${daysRemaining}d`,
    };
  }
  return { status: EXPIRY_STATUS.OK, daysRemaining, label: `${daysRemaining}d left` };
}

/** Determine worst expiry state across shelf products. */
export function getShelfExpiryStatus(
  shelf,
  warningDays = RUNTIME_CONFIG.expiry_warning_days,
  referenceDate = new Date()
) {
  let hasWarning = false;
  for (const product of shelf?.products || []) {
    const info = getProductExpiryInfo(product.expiration_date, warningDays, referenceDate);
    if (info.status === EXPIRY_STATUS.EXPIRED) {
      return EXPIRY_STATUS.EXPIRED;
    }
    if (info.status === EXPIRY_STATUS.SOON) {
      hasWarning = true;
    }
  }
  return hasWarning ? EXPIRY_STATUS.SOON : EXPIRY_STATUS.OK;
}

/** Display global status alert safely. */
export function showAlert(message, type = ALERT_TYPES.INFO) {
  const banner = document.getElementById("alert-banner");
  const textNode = document.getElementById("alert-message");
  if (!banner || !textNode) {
    return;
  }
  textNode.textContent = String(message ?? "");
  banner.className = `alert-banner ${type}`;
  banner.hidden = false;

  if (alertHideTimer !== null) {
    window.clearTimeout(alertHideTimer);
  }
  alertHideTimer = window.setTimeout(() => {
    hideAlert();
  }, UI_TIMERS.ALERT_AUTO_HIDE_MS);
}

/** Hide global status alert. */
export function hideAlert() {
  const banner = document.getElementById("alert-banner");
  if (banner) {
    banner.hidden = true;
  }
  if (alertHideTimer !== null) {
    window.clearTimeout(alertHideTimer);
    alertHideTimer = null;
  }
}

/** Lock controls while async request runs. */
export function setLoading(isLoading, elements = []) {
  for (const element of elements) {
    if (!element) {
      continue;
    }
    element.disabled = Boolean(isLoading);
    element.setAttribute("aria-busy", isLoading ? "true" : "false");
  }
}

function validateTextField(rawValue, fieldLabel, minLen, maxLen) {
  const cleaned = typeof rawValue === "string" ? rawValue.trim() : "";
  if (!cleaned) {
    return `${fieldLabel} cannot be empty.`;
  }
  if (cleaned.length < minLen || cleaned.length > maxLen) {
    return `${fieldLabel} length must be between ${minLen} and ${maxLen}.`;
  }
  return null;
}

function validateRange(rawValue, fieldLabel, minVal, maxVal) {
  if (
    rawValue === null ||
    rawValue === undefined ||
    (typeof rawValue === "string" && !rawValue.trim())
  ) {
    return `${fieldLabel} is required.`;
  }
  const num = Number(rawValue);
  if (!Number.isFinite(num)) {
    return `${fieldLabel} must be a finite number.`;
  }
  if (num < minVal || num > maxVal) {
    return `${fieldLabel} must be between ${minVal} and ${maxVal}.`;
  }
  return null;
}

/** Validate new supermarket input against backend limits. */
export function validateStoreForm({ name, location, width, height }) {
  const limits = RUNTIME_CONFIG.store_limits;
  return (
    validateTextField(name, "Store name", TEXT_LIMITS.MIN_TEXT, TEXT_LIMITS.MAX_NAME) ||
    validateTextField(location, "Location", TEXT_LIMITS.MIN_TEXT, TEXT_LIMITS.MAX_LOCATION) ||
    validateRange(width, "Width", limits.min_width_m, limits.max_width_m) ||
    validateRange(height, "Height", limits.min_height_m, limits.max_height_m)
  );
}

/** Validate shelf form values against backend limits. */
export function validateShelfForm({
  shelfNumber,
  label,
  x,
  y,
  width,
  height,
  shape,
  rotation,
  store,
}) {
  const limits = RUNTIME_CONFIG.shelf_limits;
  if (
    shelfNumber === null ||
    shelfNumber === undefined ||
    (typeof shelfNumber === "string" && !shelfNumber.trim())
  ) {
    return "Shelf number is required.";
  }
  const parsedNum = Number(shelfNumber);
  if (!Number.isInteger(parsedNum)) {
    return "Shelf number must be a whole integer.";
  }
  const basicErr =
    validateRange(parsedNum, "Shelf number", limits.min_number, limits.max_number) ||
    validateTextField(label, "Label", TEXT_LIMITS.MIN_TEXT, TEXT_LIMITS.MAX_LABEL) ||
    validateRange(x, "X", 0, RUNTIME_CONFIG.store_limits.max_width_m) ||
    validateRange(y, "Y", 0, RUNTIME_CONFIG.store_limits.max_height_m) ||
    validateRange(width, "Width", limits.min_width_m, limits.max_width_m) ||
    validateRange(height, "Height", limits.min_height_m, limits.max_height_m);
  if (basicErr) {
    return basicErr;
  }
  if (shape !== undefined && !limits.shapes.includes(shape)) {
    return `Shelf shape '${shape}' is not supported.`;
  }
  if (rotation !== undefined && !limits.rotations.includes(Number(rotation))) {
    return "Shelf rotation must be 0, 90, 180, or 270.";
  }
  if (!store) {
    return "Select a supermarket first.";
  }
  return validateShelfInStore({
    store,
    shelfNumber: parsedNum,
    rect: { x: Number(x), y: Number(y), width: Number(width), height: Number(height) },
  });
}

/** Find closest free non-overlapping placement for a duplicated shelf. */
export function findNearestFreeShelfRect(store, sourceShelf, step = RUNTIME_CONFIG.grid_snap_step_m) {
  if (!store || !sourceShelf) {
    return null;
  }
  const safeStep = step > 0 ? step : RUNTIME_CONFIG.grid_snap_step_m;
  const w = sourceShelf.width;
  const h = sourceShelf.height;
  const candidates = [
    { x: sourceShelf.x + w + safeStep, y: sourceShelf.y },
    { x: sourceShelf.x + w, y: sourceShelf.y },
    { x: sourceShelf.x, y: sourceShelf.y + h + safeStep },
    { x: sourceShelf.x, y: sourceShelf.y + h },
    { x: sourceShelf.x - w - safeStep, y: sourceShelf.y },
    { x: sourceShelf.x - w, y: sourceShelf.y },
    { x: sourceShelf.x, y: sourceShelf.y - h - safeStep },
    { x: sourceShelf.x, y: sourceShelf.y - h },
  ];

  for (const pos of candidates) {
    const rect = {
      x: snapToGrid(pos.x, safeStep),
      y: snapToGrid(pos.y, safeStep),
      width: w,
      height: h,
    };
    if (validateShelfInStore({ store, shelfNumber: -1, rect }) === null) {
      return rect;
    }
  }

  for (let y = 0; y <= store.height - h + FLOAT_TOLERANCE; y = snapToGrid(y + safeStep, safeStep)) {
    for (let x = 0; x <= store.width - w + FLOAT_TOLERANCE; x = snapToGrid(x + safeStep, safeStep)) {
      const rect = { x, y, width: w, height: h };
      if (validateShelfInStore({ store, shelfNumber: -1, rect }) === null) {
        return rect;
      }
    }
  }
  return null;
}

/** Check shelf bounds and overlap inside store. */
export function validateShelfInStore({ store, shelfNumber, rect }) {
  if (
    rect.x < -FLOAT_TOLERANCE ||
    rect.y < -FLOAT_TOLERANCE ||
    rect.x + rect.width > store.width + FLOAT_TOLERANCE ||
    rect.y + rect.height > store.height + FLOAT_TOLERANCE
  ) {
    return `Shelf ${shelfNumber} exceeds store boundaries (${store.width}m × ${store.height}m).`;
  }
  if (RUNTIME_CONFIG.allow_shelf_overlap) {
    return null;
  }
  for (const other of store.shelves || []) {
    if (other.shelf_number === shelfNumber) {
      continue;
    }
    const separatedX =
      rect.x + rect.width <= other.x + FLOAT_TOLERANCE ||
      other.x + other.width <= rect.x + FLOAT_TOLERANCE;
    const separatedY =
      rect.y + rect.height <= other.y + FLOAT_TOLERANCE ||
      other.y + other.height <= rect.y + FLOAT_TOLERANCE;
    if (!(separatedX || separatedY)) {
      return `Shelf ${shelfNumber} overlaps shelf ${other.shelf_number}.`;
    }
  }
  return null;
}

/** Validate login form matching backend schema bounds. */
export function validateLoginForm({ username, password }) {
  const userErr = validateTextField(
    username,
    "Username",
    TEXT_LIMITS.MIN_USERNAME,
    TEXT_LIMITS.MAX_USERNAME
  );
  if (userErr) {
    return userErr;
  }
  if (typeof password !== "string" || password.length < TEXT_LIMITS.MIN_PASSWORD) {
    return `Password must be at least ${TEXT_LIMITS.MIN_PASSWORD} characters.`;
  }
  const byteLength = new TextEncoder().encode(password).length;
  if (byteLength > TEXT_LIMITS.MAX_PASSWORD_BYTES) {
    return `Password must not exceed ${TEXT_LIMITS.MAX_PASSWORD_BYTES} UTF-8 bytes.`;
  }
  return null;
}

/** Validate product payload against backend schema limits. */
export function validateProductForm({ name, barcode, expirationDate, shelfNumber, posX, posY }) {
  const nameErr = validateTextField(name, "Product name", TEXT_LIMITS.MIN_TEXT, TEXT_LIMITS.MAX_NAME);
  if (nameErr) {
    return nameErr;
  }

  const cleanedBarcode = typeof barcode === "string" ? barcode.trim() : "";
  const { min_length: minBarcode, max_length: maxBarcode } = RUNTIME_CONFIG.barcode_limits;
  if (
    !BARCODE_REGEX.test(cleanedBarcode) ||
    cleanedBarcode.length < minBarcode ||
    cleanedBarcode.length > maxBarcode
  ) {
    return `Barcode must contain ${minBarcode} to ${maxBarcode} digits.`;
  }

  if (parseStrictIsoUtcMs(expirationDate) === null) {
    return "Expiration date must be a valid YYYY-MM-DD date.";
  }

  const parsedShelf = Number(shelfNumber);
  const { min_number: minShelf, max_number: maxShelf } = RUNTIME_CONFIG.shelf_limits;
  if (!Number.isInteger(parsedShelf) || parsedShelf < minShelf || parsedShelf > maxShelf) {
    return `Shelf number must be between ${minShelf} and ${maxShelf}.`;
  }

  if (posX !== undefined) {
    const errX = validateRange(posX, "Horizontal position", PRODUCT_POS_LIMITS.MIN, PRODUCT_POS_LIMITS.MAX);
    if (errX) {
      return errX;
    }
  }
  if (posY !== undefined) {
    const errY = validateRange(posY, "Row depth", PRODUCT_POS_LIMITS.MIN, PRODUCT_POS_LIMITS.MAX);
    if (errY) {
      return errY;
    }
  }
  return null;
}