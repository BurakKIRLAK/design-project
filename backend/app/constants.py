"""Centralized domain limits and rules."""

COORDINATE_UNIT = "m"
GRID_SNAP_STEP_M = 0.5
MIN_COORDINATE_M = 0.0
FLOAT_TOLERANCE = 1e-9

MIN_STORE_WIDTH_M = 5.0
MAX_STORE_WIDTH_M = 200.0
MIN_STORE_HEIGHT_M = 5.0
MAX_STORE_HEIGHT_M = 200.0

MIN_SHELF_WIDTH_M = 0.5
MAX_SHELF_WIDTH_M = 50.0
MIN_SHELF_HEIGHT_M = 0.5
MAX_SHELF_HEIGHT_M = 50.0
MIN_SHELF_NUMBER = 1
MAX_SHELF_NUMBER = 9999
ALLOW_SHELF_OVERLAP = False

SHELF_SHAPE_RECTANGLE = "rectangle"
SHELF_SHAPE_CIRCLE = "circle"
SHELF_SHAPE_TRIANGLE = "triangle"
SHELF_SHAPE_CAPSULE = "capsule"
VALID_SHELF_SHAPES = (
    SHELF_SHAPE_RECTANGLE,
    SHELF_SHAPE_CIRCLE,
    SHELF_SHAPE_TRIANGLE,
    SHELF_SHAPE_CAPSULE,
)
DEFAULT_SHELF_SHAPE = SHELF_SHAPE_RECTANGLE

VALID_SHELF_ROTATIONS = (0, 90, 180, 270)
DEFAULT_SHELF_ROTATION = 0

SHELF_TYPE_STANDARD = "standard"
SHELF_TYPE_ISLAND_FRIDGE = "island_fridge"
SHELF_TYPE_WALL_COOLER = "wall_cooler"
VALID_SHELF_TYPES = (
    SHELF_TYPE_STANDARD,
    SHELF_TYPE_ISLAND_FRIDGE,
    SHELF_TYPE_WALL_COOLER,
)
DEFAULT_SHELF_TYPE = SHELF_TYPE_STANDARD

# Expiry-safe palette strictly excluding yellow/amber/orange/red alert hues.
SHELF_COLOR_EMERALD = "emerald"
SHELF_COLOR_SKY = "sky"
SHELF_COLOR_TEAL = "teal"
SHELF_COLOR_INDIGO = "indigo"
SHELF_COLOR_VIOLET = "violet"
SHELF_COLOR_SLATE = "slate"
VALID_SHELF_COLORS = (
    SHELF_COLOR_EMERALD,
    SHELF_COLOR_SKY,
    SHELF_COLOR_TEAL,
    SHELF_COLOR_INDIGO,
    SHELF_COLOR_VIOLET,
    SHELF_COLOR_SLATE,
)
DEFAULT_SHELF_COLOR = SHELF_COLOR_EMERALD
SHELF_COLOR_PALETTE = (
    {"name": SHELF_COLOR_EMERALD, "label": "Emerald", "hex": "#10b981"},
    {"name": SHELF_COLOR_SKY, "label": "Sky", "hex": "#0ea5e9"},
    {"name": SHELF_COLOR_TEAL, "label": "Teal", "hex": "#14b8a6"},
    {"name": SHELF_COLOR_INDIGO, "label": "Indigo", "hex": "#6366f1"},
    {"name": SHELF_COLOR_VIOLET, "label": "Violet", "hex": "#8b5cf6"},
    {"name": SHELF_COLOR_SLATE, "label": "Slate", "hex": "#64748b"},
)

SHELF_ICON_BOX = "box"
SHELF_ICON_SNOWFLAKE = "snowflake"
SHELF_ICON_CUP = "cup"
SHELF_ICON_BREAD = "bread"
SHELF_ICON_BOTTLE = "bottle"
SHELF_ICON_TAG = "tag"
VALID_SHELF_ICONS = (
    SHELF_ICON_BOX,
    SHELF_ICON_SNOWFLAKE,
    SHELF_ICON_CUP,
    SHELF_ICON_BREAD,
    SHELF_ICON_BOTTLE,
    SHELF_ICON_TAG,
)
DEFAULT_SHELF_ICON = SHELF_ICON_BOX

FIXTURE_TYPE_SWING_DOOR = "swing_door"
FIXTURE_TYPE_SLIDING_DOOR = "sliding_door"
FIXTURE_TYPE_FIRE_EXIT = "fire_exit"
FIXTURE_TYPE_CHECKOUT = "checkout"
FIXTURE_TYPE_STORAGE_ZONE = "storage_zone"
VALID_FIXTURE_TYPES = (
    FIXTURE_TYPE_SWING_DOOR,
    FIXTURE_TYPE_SLIDING_DOOR,
    FIXTURE_TYPE_FIRE_EXIT,
    FIXTURE_TYPE_CHECKOUT,
    FIXTURE_TYPE_STORAGE_ZONE,
)
OPEN_SIDE_LEFT = "left"
OPEN_SIDE_RIGHT = "right"
OPEN_SIDE_NONE = "none"
VALID_FIXTURE_OPEN_SIDES = (OPEN_SIDE_LEFT, OPEN_SIDE_RIGHT, OPEN_SIDE_NONE)
DEFAULT_FIXTURE_OPEN_SIDE = OPEN_SIDE_LEFT

MIN_FIXTURE_WIDTH_M = 0.5
MAX_FIXTURE_WIDTH_M = 50.0
MIN_FIXTURE_HEIGHT_M = 0.5
MAX_FIXTURE_HEIGHT_M = 50.0

DEFAULT_AISLE_GAP_M = 1.5
MIN_AISLE_GAP_M = 0.5
MAX_AISLE_GAP_M = 10.0

MAX_TEMPLATES_PER_USER = 50

MIN_PRODUCT_POS = 0.0
MAX_PRODUCT_POS = 1.0
DEFAULT_PRODUCT_POS_X = 0.5
DEFAULT_PRODUCT_POS_Y = 0.5
PRODUCT_FRONT_ROW_THRESHOLD = 0.5

DATE_FORMAT = "%Y-%m-%d"
ISO_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
EXPIRY_WARNING_DAYS = 7

MIN_BARCODE_LENGTH = 8
MAX_BARCODE_LENGTH = 14
BARCODE_PATTERN = r"^\d+$"

MIN_TEXT_LENGTH = 1
MAX_ID_LENGTH = 64
MAX_NAME_LENGTH = 100
MAX_LOCATION_LENGTH = 150
MAX_LABEL_LENGTH = 50
MIN_USERNAME_LENGTH = 3
MAX_USERNAME_LENGTH = 50
USERNAME_PATTERN = r"^[a-zA-Z0-9_.-]+$"
MAX_HASH_LENGTH = 255

ROLE_MANAGER = "manager"
ROLE_ADMIN = "admin"
VALID_USER_ROLES = (ROLE_MANAGER, ROLE_ADMIN)

ERR_REQUIRED_TEXT = "{field} cannot be empty."
ERR_INVALID_TYPE = "{field} must be a {expected}."
ERR_TEXT_LENGTH = "{field} length must be between {min_len} and {max_len}."
ERR_NUMBER_RANGE = "{field} must be between {min_val} and {max_val}."
ERR_INVALID_DATE = "Date '{value}' must match YYYY-MM-DD."
ERR_INVALID_BARCODE = "Barcode '{value}' must contain 8 to 14 digits."
ERR_INVALID_USERNAME = "Username '{value}' contains unsupported characters."
ERR_INVALID_ROLE = "Role '{value}' is not supported."
ERR_INVALID_SHELF_SHAPE = "Shelf shape '{value}' is not supported."
ERR_INVALID_SHELF_ROTATION = "Shelf rotation '{value}' must be 0, 90, 180, or 270."
ERR_INVALID_SHELF_TYPE = "Shelf type '{value}' is not supported."
ERR_INVALID_SHELF_COLOR = "Shelf color '{value}' is not supported."
ERR_INVALID_SHELF_ICON = "Shelf icon '{value}' is not supported."
ERR_INVALID_FIXTURE_TYPE = "Fixture type '{value}' is not supported."
ERR_INVALID_FIXTURE_OPEN_SIDE = "Fixture open side '{value}' is not supported."
ERR_INVALID_MIGRATION_FILE = "Migration filename '{filename}' must match NNN_name.sql."
ERR_DUPLICATE_MIGRATION_VERSION = "Duplicate migration version {version}."
ERR_MIGRATION_CHECKSUM = "Checksum mismatch for applied migration '{filename}'."
ERR_INVALID_MIGRATION_NAME = "Migration name must contain alphanumeric characters."
ERR_INVALID_GRID_STEP = "Grid step must be greater than zero."
ERR_SHELF_OUT_OF_BOUNDS = "Shelf {shelf_number} exceeds store boundaries."
ERR_SHELF_OVERLAP = "Shelf {shelf_number} overlaps another shelf."
ERR_DUPLICATE_SHELF = "Shelf {shelf_number} already exists in store."
ERR_DUPLICATE_BARCODE = "Barcode '{barcode}' already exists in store."
ERR_SHELF_MISMATCH = "Product shelf number {product_shelf} does not match shelf {shelf_number}."
ERR_SHELF_NOT_EMPTY = "Remove products before deleting shelf {shelf_number}."
ERR_STORE_TOO_SMALL = "Store size cannot exclude existing shelf {shelf_number}."
ERR_STORE_TOO_SMALL_FIXTURE = "Store size cannot exclude existing fixture '{fixture_id}'."
ERR_FIXTURE_OUT_OF_BOUNDS = "Fixture '{fixture_id}' exceeds store boundaries."
ERR_DUPLICATE_FIXTURE = "Fixture '{fixture_id}' already exists in store."
ERR_FIXTURE_OVERLAP = "Fixture '{fixture_id}' overlaps another solid fixture."
ERR_FIXTURE_SHELF_OVERLAP = "Fixture conflicts with shelf {shelf_number}."
ERR_SHELF_FIXTURE_OVERLAP = "Shelf {shelf_number} overlaps solid fixture ({fixture_type})."
ERR_SHELF_FIRE_EXIT_CLEARANCE = "Shelf {shelf_number} blocks fire exit swing clearance."
ERR_DOOR_CLEARANCE_WARNING = "Shelf {shelf_number} overlaps swing clearance of door '{door_label}'."
ERR_DUPLICATE_BATCH_SHELF = "Duplicate shelf number {shelf_number} in batch layout."
ERR_DUPLICATE_TEMPLATE = "Template '{name}' already exists."
ERR_TEMPLATE_LIMIT_REACHED = "Template limit of {limit} reached."
ERR_ITEM_NOT_FOUND = "{item} '{identifier}' was not found."

API_V1_PREFIX = "/api/v1"
APP_VERSION = "0.2.0"
DEFAULT_APP_NAME = "supermarket-catalog-api"
ENV_PRODUCTION = "production"
ENV_DEVELOPMENT = "development"

HEADER_AUTHORIZATION = "Authorization"
HEADER_DEMO_SESSION = "X-Demo-Session"
HEADER_CF_CONNECTING_IP = "CF-Connecting-IP"
HEADER_FORWARDED_FOR = "X-Forwarded-For"
HEADER_WWW_AUTHENTICATE = "WWW-Authenticate"
HEADER_RETRY_AFTER = "Retry-After"
HTTP_METHOD_OPTIONS = "OPTIONS"
AUTH_SCHEME_BEARER = "Bearer"
TOKEN_TYPE_BEARER = "bearer"
UNKNOWN_CLIENT_IP = "unknown"
CORS_ALLOW_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
CORS_ALLOW_HEADERS = ("Content-Type", HEADER_AUTHORIZATION, HEADER_DEMO_SESSION)

JWT_ALGORITHM = "HS256"
MIN_JWT_SECRET_LENGTH = 32
DEFAULT_JWT_EXPIRE_MINUTES = 1440
DEV_FALLBACK_JWT_SECRET = "dev-only-insecure-secret-change-in-production-32bytes"

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72
BCRYPT_ROUNDS = 12

DEMO_MAX_EDITS = 25
DEMO_TTL_SECONDS = 7200
DEMO_MAX_ACTIVE_SESSIONS = 200
DEMO_TOKEN_BYTES = 24
DEMO_CLEANUP_INTERVAL_SECONDS = 300

RATE_LIMIT_GENERAL_MAX = 120
RATE_LIMIT_GENERAL_WINDOW_S = 60
RATE_LIMIT_DEMO_CREATE_MAX = 5
RATE_LIMIT_DEMO_CREATE_WINDOW_S = 300
RATE_LIMIT_AUTH_LOGIN_MAX = 15
RATE_LIMIT_AUTH_LOGIN_WINDOW_S = 60
RATE_LIMIT_MAX_TRACKED_KEYS = 10_000
RATE_LIMIT_STALE_SECONDS = 3600
RATE_LIMIT_BUCKET_GENERAL = "general"
RATE_LIMIT_BUCKET_DEMO_CREATE = "demo_create"
RATE_LIMIT_BUCKET_AUTH_LOGIN = "auth_login"

SQLITE_BUSY_TIMEOUT_MS = 5000
SQLITE_MEMORY_PATH = ":memory:"
DEFAULT_SQLITE_DB_PATH = "data/supermarket.db"
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
)

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
LOG_MAX_BYTES = 5_242_880
LOG_BACKUP_COUNT = 3
DEFAULT_LOG_LEVEL = "INFO"

ERR_CODE_VALIDATION = "validation_error"
ERR_CODE_BOUNDARY = "boundary_error"
ERR_CODE_CONFLICT = "conflict_error"
ERR_CODE_NOT_FOUND = "not_found"
ERR_CODE_UNAUTHORIZED = "unauthorized"
ERR_CODE_FORBIDDEN = "forbidden"
ERR_CODE_DEMO_EXPIRED = "demo_session_expired"
ERR_CODE_DEMO_LIMIT = "demo_limit_reached"
ERR_CODE_DEMO_CAPACITY = "demo_capacity_reached"
ERR_CODE_RATE_LIMIT = "rate_limit_exceeded"
ERR_CODE_HTTP = "http_error"
ERR_CODE_INTERNAL = "internal_error"

ERR_INVALID_PASSWORD = "Password must be 8 to 72 UTF-8 bytes."
ERR_INVALID_CREDENTIALS = "Invalid username or password."
ERR_UNAUTHORIZED = "Authentication credentials are required."
ERR_TOKEN_EXPIRED = "Authentication token has expired."
ERR_INVALID_TOKEN = "Authentication token is invalid."
ERR_FORBIDDEN = "You do not have permission for this action."
ERR_DUPLICATE_USERNAME = "Username '{username}' already exists."
ERR_DEMO_EXPIRED = "Demo session has expired or was not found."
ERR_DEMO_LIMIT_REACHED = "Demo edit limit reached. Sign in or start a new demo."
ERR_DEMO_CAPACITY_REACHED = "Server demo capacity is full. Please try again later."
ERR_RATE_LIMIT_EXCEEDED = "Too many requests. Please slow down and try again."
ERR_EMPTY_UPDATE = "At least one field must be provided for update."
ERR_MISSING_JWT_SECRET = "JWT_SECRET must be at least 32 characters in production."
ERR_INVALID_CORS_ORIGIN = "CORS_ALLOWED_ORIGINS cannot use wildcard '*' or invalid origins in production."
ERR_MISSING_SEED_PASSWORD = "SEED_MANAGER_PASSWORD must be configured before seeding."
ERR_VALIDATION_FAILED = "Request validation failed."
ERR_INTERNAL_SERVER = "An unexpected server error occurred."
