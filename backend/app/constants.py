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
ERR_INVALID_GRID_STEP = "Grid step must be greater than zero."
ERR_SHELF_OUT_OF_BOUNDS = "Shelf {shelf_number} exceeds store boundaries."
ERR_SHELF_OVERLAP = "Shelf {shelf_number} overlaps another shelf."
ERR_DUPLICATE_SHELF = "Shelf {shelf_number} already exists in store."
ERR_DUPLICATE_BARCODE = "Barcode '{barcode}' already exists in store."
ERR_SHELF_MISMATCH = "Product shelf number {product_shelf} does not match shelf {shelf_number}."
ERR_SHELF_NOT_EMPTY = "Remove products before deleting shelf {shelf_number}."
ERR_STORE_TOO_SMALL = "Store size cannot exclude existing shelf {shelf_number}."
ERR_ITEM_NOT_FOUND = "{item} '{identifier}' was not found."
