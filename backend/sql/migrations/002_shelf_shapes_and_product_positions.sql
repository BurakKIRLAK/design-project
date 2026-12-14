ALTER TABLE shelves
    ADD COLUMN shape TEXT NOT NULL DEFAULT 'rectangle'
    CHECK (shape IN ('rectangle', 'circle', 'triangle', 'capsule'));

ALTER TABLE shelves
    ADD COLUMN rotation INTEGER NOT NULL DEFAULT 0
    CHECK (rotation IN (0, 90, 180, 270));

ALTER TABLE products
    ADD COLUMN pos_x REAL NOT NULL DEFAULT 0.5
    CHECK (pos_x >= 0.0 AND pos_x <= 1.0);

ALTER TABLE products
    ADD COLUMN pos_y REAL NOT NULL DEFAULT 0.5
    CHECK (pos_y >= 0.0 AND pos_y <= 1.0);