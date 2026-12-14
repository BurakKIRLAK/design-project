/** Shared frontend constants and server config cache. */

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1"]);
const LOCAL_API_PORT = 8000;
const PRODUCTION_API_BASE_URL = "https://api.supermarket-catalog.example.com";

/** Detect backend base URL from host. */
export function resolveApiBaseUrl() {
  const { hostname, protocol } = window.location;
  if (LOCAL_HOSTS.has(hostname)) {
    const safeProtocol = protocol === "https:" ? "https:" : "http:";
    return `${safeProtocol}//${hostname}:${LOCAL_API_PORT}`;
  }
  return PRODUCTION_API_BASE_URL;
}

export const API_BASE_URL = resolveApiBaseUrl();
export const API_V1_PREFIX = "/api/v1";

export const FLOAT_TOLERANCE = 1e-9;
export const MS_PER_DAY = 86_400_000;

export const STORAGE_KEYS = Object.freeze({
  AUTH_TOKEN: "sc_auth_token",
  DEMO_SESSION_ID: "sc_demo_session_id",
  ACTIVE_STORE_ID: "sc_active_store_id",
});

export const HEADERS = Object.freeze({
  AUTHORIZATION: "Authorization",
  DEMO_SESSION: "X-Demo-Session",
  CONTENT_TYPE: "Content-Type",
});

export const ERROR_CODES = Object.freeze({
  VALIDATION: "validation_error",
  BOUNDARY: "boundary_error",
  CONFLICT: "conflict_error",
  NOT_FOUND: "not_found",
  UNAUTHORIZED: "unauthorized",
  FORBIDDEN: "forbidden",
  DEMO_EXPIRED: "demo_session_expired",
  DEMO_LIMIT: "demo_limit_reached",
  DEMO_CAPACITY: "demo_capacity_reached",
  RATE_LIMIT: "rate_limit_exceeded",
  HTTP: "http_error",
  INTERNAL: "internal_error",
  NETWORK: "network_error",
});

export const TEXT_LIMITS = Object.freeze({
  MIN_TEXT: 1,
  MAX_NAME: 100,
  MAX_LOCATION: 150,
  MAX_LABEL: 50,
  MIN_USERNAME: 3,
  MAX_USERNAME: 50,
  MIN_PASSWORD: 8,
  MAX_PASSWORD_BYTES: 72,
});

export const CANVAS_CONFIG = Object.freeze({
  MAX_DEVICE_PIXEL_RATIO: 2,
  MIN_STAGE_SCALE: 0.4,
  MAX_STAGE_SCALE: 4.0,
  ZOOM_STEP_FACTOR: 1.2,
  CANVAS_PADDING_PX: 24,
  DRAG_DISTANCE_PX: 9,
  MIN_DRAW_AREA_PX: 120,
  MIN_RESIZE_DIM_PX: 10,
  DEFAULT_PIXELS_PER_METER: 20,
  MIN_GRID_STEP_M: 0.5,
  MIN_ZOOM_SCALE_GUARD: 0.1,
  GEOMETRY_EPSILON: 1e-4,
  ANCHOR_SIZE_PX: 10,
  SHELF_CORNER_RADIUS_PX: 4,
  SHELF_LABEL_PADDING_PX: 6,
  SHELF_LABEL_BOTTOM_RESERVE_PX: 28,
  SHELF_LABEL_MIN_SIZE_PX: 12,
  SHELF_LABEL_FONT_SIZE_PX: 12,
  SHELF_BTN_MAX_W_PX: 76,
  SHELF_BTN_OFFSET_PX: 4,
  SHELF_BTN_FONT_SIZE_PX: 10,
  GRID_LABEL_MIN_PPM: 14,
  GRID_LABEL_FONT_SIZE_PX: 10,
  TOUCH_TARGET_PX: 44,
  BUTTON_MIN_W_PX: 54,
  BUTTON_H_PX: 22,
  GRID_BG_COLOR: "#ffffff",
  GRID_BORDER_COLOR: "#334155",
  GRID_MAJOR_COLOR: "#cbd5e1",
  GRID_MINOR_COLOR: "#eef2f6",
  GRID_LABEL_COLOR: "#64748b",
  SHELF_FILL_COLOR: "#dbeafe",
  SHELF_SELECTED_FILL: "#bfdbfe",
  SHELF_SAVING_FILL: "#e0f2fe",
  SHELF_WARNING_FILL: "#fef3c7",
  SHELF_WARNING_STROKE: "#d97706",
  SHELF_EXPIRED_FILL: "#fee2e2",
  SHELF_EXPIRED_STROKE: "#dc2626",
  SHELF_STROKE_COLOR: "#1d4ed8",
  SHELF_SELECTED_STROKE: "#0f766e",
  SHELF_MATCH_STROKE: "#7c3aed",
  SHELF_BTN_FILL: "#1e293b",
  SHELF_BTN_TEXT: "#ffffff",
  SHELF_TEXT_COLOR: "#0f172a",
});

export const EXPIRY_STATUS = Object.freeze({
  EXPIRED: "expired",
  SOON: "soon",
  OK: "ok",
});

export const UI_TIMERS = Object.freeze({
  ALERT_AUTO_HIDE_MS: 5000,
  DEMO_TICK_INTERVAL_MS: 30000,
  SEARCH_DEBOUNCE_MS: 300,
  HAPTIC_TAP_MS: 12,
});

export const ALERT_TYPES = Object.freeze({
  INFO: "is-info",
  SUCCESS: "is-success",
  WARNING: "is-warning",
  ERROR: "is-error",
});

export const RUNTIME_CONFIG = {
  api_version: API_V1_PREFIX,
  coordinate_unit: "m",
  grid_snap_step_m: 0.5,
  allow_shelf_overlap: false,
  expiry_warning_days: 7,
  store_limits: {
    min_width_m: 5.0,
    max_width_m: 200.0,
    min_height_m: 5.0,
    max_height_m: 200.0,
  },
  shelf_limits: {
    min_width_m: 0.5,
    max_width_m: 50.0,
    min_height_m: 0.5,
    max_height_m: 50.0,
    min_number: 1,
    max_number: 9999,
    shapes: ["rectangle", "circle", "triangle", "capsule"],
    rotations: [0, 90, 180, 270],
  },
  barcode_limits: {
    min_length: 8,
    max_length: 14,
  },
  demo_limits: {
    max_edits: 25,
    ttl_seconds: 7200,
  },
};

/** Merge backend /config response into runtime config. */
export function applyServerConfig(serverConfig) {
  if (!serverConfig || typeof serverConfig !== "object") {
    return;
  }
  Object.assign(RUNTIME_CONFIG, serverConfig);
}