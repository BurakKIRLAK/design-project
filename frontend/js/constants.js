/** Shared frontend constants, themes, and server config cache. */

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
export const GRID_SNAP_SCALE = 1e6;
export const MS_PER_DAY = 86_400_000;

export const TIME_UNITS = Object.freeze({
  MS_PER_SECOND: 1000,
  SECONDS_PER_MINUTE: 60,
  SECONDS_PER_HOUR: 3600,
  DATE_PAD_WIDTH: 2,
});

export const HTTP_STATUS = Object.freeze({
  UNAUTHORIZED: 401,
  CONFLICT: 409,
  GONE: 410,
});

export const THEME_MODES = Object.freeze({
  LIGHT: "light",
  DARK: "dark",
});

export const DRAWER_TABS = Object.freeze({
  PRODUCTS: "products",
  LAYOUT: "layout",
});

export const PRODUCT_ROW_FILTERS = Object.freeze({
  ALL: "all",
  FRONT: "front",
  BACK: "back",
});

export const SHELF_SHAPES = Object.freeze({
  RECTANGLE: "rectangle",
  CIRCLE: "circle",
  TRIANGLE: "triangle",
  CAPSULE: "capsule",
});

export const ROTATION_CONFIG = Object.freeze({
  STEP_DEG: 90,
  FULL_DEG: 360,
  HALF_TURN_DEG: 180,
  QUARTER_TURN_DEG: 90,
  THREE_QUARTER_TURN_DEG: 270,
});

export const PRODUCT_POS_LIMITS = Object.freeze({
  MIN: 0.0,
  MAX: 1.0,
  DEFAULT_X: 0.5,
  DEFAULT_Y: 0.5,
  FRONT_ROW_THRESHOLD: 0.5,
  FRONT_DEFAULT_Y: 0.75,
  BACK_DEFAULT_Y: 0.25,
  SLOT_CENTER_X: 0.5,
  SLOT_LEFT_BOUND: 0.33,
  SLOT_RIGHT_BOUND: 0.67,
  SLOT_MATCH_TOLERANCE: 0.16,
  PIN_CLAMP_MIN: 0.04,
  PIN_CLAMP_MAX: 0.96,
  PRECISION_SCALE: 100,
});

export const STORAGE_KEYS = Object.freeze({
  AUTH_TOKEN: "sc_auth_token",
  DEMO_SESSION_ID: "sc_demo_session_id",
  ACTIVE_STORE_ID: "sc_active_store_id",
  THEME: "sc_theme",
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

export const THEMES = Object.freeze({
  [THEME_MODES.LIGHT]: Object.freeze({
    gridBg: "#ffffff",
    gridBorder: "#334155",
    gridMajor: "#cbd5e1",
    gridMinor: "#f1f5f9",
    rulerTick: "#64748b",
    rulerText: "#475569",
    shelfFill: "#ecfdf5",
    shelfSelectedFill: "#d1fae5",
    shelfSavingFill: "#e0f2fe",
    shelfWarningFill: "#fef3c7",
    shelfWarningStroke: "#d97706",
    shelfExpiredFill: "#fee2e2",
    shelfExpiredStroke: "#dc2626",
    shelfStroke: "#059669",
    shelfSelectedStroke: "#047857",
    shelfMatchStroke: "#7c3aed",
    frontEdgeStripe: "#0284c7",
    guideLine: "#6366f1",
    invalidStroke: "#dc2626",
    invalidFill: "rgba(220, 38, 38, 0.16)",
    dotOk: "#059669",
    dotSoon: "#d97706",
    dotExpired: "#dc2626",
    dotStroke: "#ffffff",
    shelfBtnFill: "#0f172a",
    shelfBtnText: "#ffffff",
    shelfText: "#0f172a",
  }),
  [THEME_MODES.DARK]: Object.freeze({
    gridBg: "#111827",
    gridBorder: "#475569",
    gridMajor: "#334155",
    gridMinor: "#1e293b",
    rulerTick: "#94a3b8",
    rulerText: "#94a3b8",
    shelfFill: "#064e3b",
    shelfSelectedFill: "#065f46",
    shelfSavingFill: "#1e3a5f",
    shelfWarningFill: "#451a03",
    shelfWarningStroke: "#f59e0b",
    shelfExpiredFill: "#450a0a",
    shelfExpiredStroke: "#f87171",
    shelfStroke: "#10b981",
    shelfSelectedStroke: "#34d399",
    shelfMatchStroke: "#a78bfa",
    frontEdgeStripe: "#38bdf8",
    guideLine: "#818cf8",
    invalidStroke: "#f87171",
    invalidFill: "rgba(248, 113, 113, 0.22)",
    dotOk: "#10b981",
    dotSoon: "#f59e0b",
    dotExpired: "#f87171",
    dotStroke: "#0f172a",
    shelfBtnFill: "#334155",
    shelfBtnText: "#f8fafc",
    shelfText: "#f1f5f9",
  }),
});

/** Return canvas color tokens for given or active theme. */
export function getThemeColors(themeMode) {
  const resolved =
    themeMode ||
    (typeof document !== "undefined" ? document.documentElement.dataset.theme : null) ||
    THEME_MODES.LIGHT;
  return THEMES[resolved === THEME_MODES.DARK ? THEME_MODES.DARK : THEME_MODES.LIGHT];
}

export const CANVAS_CONFIG = Object.freeze({
  MAX_DEVICE_PIXEL_RATIO: 2,
  MIN_STAGE_SCALE: 0.4,
  MAX_STAGE_SCALE: 4.0,
  DEFAULT_STAGE_SCALE: 1,
  ZOOM_STEP_FACTOR: 1.2,
  CANVAS_PADDING_PX: 34,
  DRAG_DISTANCE_PX: 9,
  MIN_STAGE_SIZE_PX: 1,
  MIN_DRAW_AREA_PX: 120,
  MIN_RESIZE_DIM_PX: 10,
  DEFAULT_PIXELS_PER_METER: 20,
  MIN_GRID_STEP_M: 0.5,
  FINE_SNAP_STEP_M: 0.1,
  NUDGE_FINE_STEP_M: 0.1,
  MIN_ZOOM_SCALE_GUARD: 0.1,
  GEOMETRY_EPSILON: 1e-4,
  PPM_PRECISION_DIGITS: 4,
  CENTER_DIVISOR: 2,
  MIN_PINCH_TOUCHES: 2,
  ANCHOR_SIZE_PX: 10,
  GRID_BORDER_WIDTH_PX: 2,
  GRID_MAJOR_STROKE_WIDTH_PX: 1,
  GRID_MINOR_STROKE_WIDTH_PX: 0.6,
  RULER_TICK_LEN_PX: 5,
  RULER_TOP_LABEL_Y_PX: -16,
  RULER_LEFT_LABEL_X_PX: -24,
  RULER_LEFT_LABEL_W_PX: 18,
  RULER_FONT_SIZE_PX: 9,
  RULER_STEP_DENSE_PPM: 22,
  RULER_STEP_MEDIUM_PPM: 12,
  RULER_STEP_MEDIUM_M: 2,
  RULER_STEP_COARSE_M: 5,
  SHELF_CORNER_RADIUS_PX: 6,
  SHELF_STROKE_WIDTH_PX: 1.5,
  SHELF_SELECTED_STROKE_WIDTH_PX: 2.5,
  SHELF_HIGHLIGHT_STROKE_WIDTH_PX: 3.5,
  SHELF_HIGHLIGHT_SHADOW_BLUR_PX: 10,
  SHELF_HIGHLIGHT_SHADOW_OPACITY: 0.45,
  FRONT_STRIPE_THICKNESS_PX: 4,
  FRONT_STRIPE_INSET_PX: 5,
  FRONT_STRIPE_OFFSET_PX: 3,
  FRONT_ARC_SEGMENTS: 12,
  FRONT_ARC_START_RAD: Math.PI * 0.25,
  FRONT_ARC_END_RAD: Math.PI * 0.75,
  CAPSULE_STRIPE_RATIO: 0.25,
  GUIDE_ALIGN_TOLERANCE_M: 0.25,
  GUIDE_STROKE_WIDTH_PX: 1,
  GUIDE_DASH: [5, 4],
  INVALID_DASH: [6, 4],
  LOD_PRODUCT_DOTS_SCALE: 1.3,
  PRODUCT_DOT_RADIUS_PX: 3.5,
  PRODUCT_DOT_STROKE_WIDTH_PX: 1,
  TRIANGLE_INV_CENTROID_FACTOR: 0.38,
  TRIANGLE_SAFE_WIDTH_RATIO: 0.58,
  CIRCLE_INNER_RATIO: 0.72,
  MIN_SHAPE_TEXT_W_PX: 24,
  RADIAL_DOT_MAX_NORM: 0.72,
  TRIANGLE_DOT_MIN_Y: 0.18,
  TRIANGLE_DOT_MAX_Y: 0.88,
  TRIANGLE_DOT_SPREAD: 0.76,
  CAPSULE_DOT_MIN_X: 0.14,
  CAPSULE_DOT_MAX_X: 0.86,
  RECT_DOT_MIN: 0.1,
  RECT_DOT_MAX: 0.9,
  SHELF_LABEL_PADDING_PX: 6,
  SHELF_LABEL_BOTTOM_RESERVE_PX: 28,
  SHELF_LABEL_MIN_SIZE_PX: 12,
  SHELF_LABEL_FONT_SIZE_PX: 12,
  SHELF_BTN_MAX_W_PX: 76,
  SHELF_BTN_OFFSET_PX: 4,
  SHELF_BTN_MIN_EDGE_PX: 2,
  SHELF_BTN_CORNER_RADIUS_PX: 4,
  SHELF_BTN_FONT_SIZE_PX: 10,
  TOUCH_TARGET_PX: 44,
  BUTTON_MIN_W_PX: 52,
  BUTTON_H_PX: 22,
});

export const EXPIRY_STATUS = Object.freeze({
  EXPIRED: "expired",
  SOON: "soon",
  OK: "ok",
});

export const UI_TIMERS = Object.freeze({
  ALERT_AUTO_HIDE_MS: 4500,
  DEMO_TICK_INTERVAL_MS: 30000,
  SEARCH_DEBOUNCE_MS: 300,
  NUDGE_COMMIT_DEBOUNCE_MS: 280,
  MINIMAP_DRAG_THRESHOLD_PX: 4,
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