CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    hashed_password TEXT NOT NULL,
    role TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS supermarkets (
    supermarket_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (owner_user_id) REFERENCES users (user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_supermarkets_owner
    ON supermarkets (owner_user_id);

CREATE TABLE IF NOT EXISTS shelves (
    supermarket_id TEXT NOT NULL,
    shelf_number INTEGER NOT NULL,
    label TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    PRIMARY KEY (supermarket_id, shelf_number),
    FOREIGN KEY (supermarket_id) REFERENCES supermarkets (supermarket_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    supermarket_id TEXT NOT NULL,
    shelf_number INTEGER NOT NULL,
    name TEXT NOT NULL,
    barcode TEXT NOT NULL,
    expiration_date TEXT NOT NULL,
    FOREIGN KEY (supermarket_id, shelf_number)
        REFERENCES shelves (supermarket_id, shelf_number)
        ON DELETE RESTRICT,
    UNIQUE (supermarket_id, barcode)
);

CREATE INDEX IF NOT EXISTS idx_products_store_shelf
    ON products (supermarket_id, shelf_number);

CREATE INDEX IF NOT EXISTS idx_products_store_name
    ON products (supermarket_id, name);