ALTER TABLE shelves
    ADD COLUMN shape TEXT NOT NULL DEFAULT 'rectangle'
    CHECK (shape IN ('rectangle', 'circle', 'triangle', 'capsule'));

ALTER TABLE shelves
    ADD COLUMN rotation INTEGER NOT NULL DEFAULT 0
    CHECK (rotation IN (0, 90, 180, 270));

CREATE TABLE products_new (
    product_id TEXT PRIMARY KEY,
    supermarket_id TEXT NOT NULL,
    shelf_number INTEGER NOT NULL,
    name TEXT NOT NULL,
    barcode TEXT NOT NULL,
    expiration_date TEXT NOT NULL,
    pos_x REAL NOT NULL DEFAULT 0.5 CHECK (pos_x >= 0.0 AND pos_x <= 1.0),
    pos_y REAL NOT NULL DEFAULT 0.5 CHECK (pos_y >= 0.0 AND pos_y <= 1.0),
    FOREIGN KEY (supermarket_id, shelf_number)
        REFERENCES shelves (supermarket_id, shelf_number)
        ON DELETE RESTRICT,
    UNIQUE (supermarket_id, barcode)
);

INSERT INTO products_new (
    product_id,
    supermarket_id,
    shelf_number,
    name,
    barcode,
    expiration_date,
    pos_x,
    pos_y
)
SELECT
    product_id,
    supermarket_id,
    shelf_number,
    name,
    barcode,
    expiration_date,
    0.5,
    0.5
FROM products;

DROP TABLE products;

ALTER TABLE products_new RENAME TO products;

CREATE INDEX IF NOT EXISTS idx_products_store_shelf
    ON products (supermarket_id, shelf_number);

CREATE INDEX IF NOT EXISTS idx_products_store_name
    ON products (supermarket_id, name);