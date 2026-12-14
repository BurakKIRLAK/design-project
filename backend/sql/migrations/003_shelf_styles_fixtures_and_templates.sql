ALTER TABLE shelves
    ADD COLUMN shelf_type TEXT NOT NULL DEFAULT 'standard'
    CHECK (shelf_type IN ('standard', 'island_fridge', 'wall_cooler'));

ALTER TABLE shelves
    ADD COLUMN color TEXT NOT NULL DEFAULT 'emerald'
    CHECK (color IN ('emerald', 'sky', 'teal', 'indigo', 'violet', 'slate'));

ALTER TABLE shelves
    ADD COLUMN icon TEXT NOT NULL DEFAULT 'box'
    CHECK (icon IN ('box', 'snowflake', 'cup', 'bread', 'bottle', 'tag'));

CREATE TABLE IF NOT EXISTS store_fixtures (
    fixture_id TEXT PRIMARY KEY,
    supermarket_id TEXT NOT NULL,
    fixture_type TEXT NOT NULL CHECK (
        fixture_type IN ('swing_door', 'sliding_door', 'fire_exit', 'checkout', 'storage_zone')
    ),
    label TEXT NOT NULL DEFAULT '',
    x REAL NOT NULL,
    y REAL NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    rotation INTEGER NOT NULL DEFAULT 0 CHECK (rotation IN (0, 90, 180, 270)),
    open_side TEXT NOT NULL DEFAULT 'left' CHECK (open_side IN ('left', 'right', 'none')),
    FOREIGN KEY (supermarket_id) REFERENCES supermarkets (supermarket_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_store_fixtures_store
    ON store_fixtures (supermarket_id);

CREATE TABLE IF NOT EXISTS shelf_templates (
    template_id TEXT PRIMARY KEY,
    owner_user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    shape TEXT NOT NULL DEFAULT 'rectangle'
        CHECK (shape IN ('rectangle', 'circle', 'triangle', 'capsule')),
    shelf_type TEXT NOT NULL DEFAULT 'standard'
        CHECK (shelf_type IN ('standard', 'island_fridge', 'wall_cooler')),
    color TEXT NOT NULL DEFAULT 'emerald'
        CHECK (color IN ('emerald', 'sky', 'teal', 'indigo', 'violet', 'slate')),
    icon TEXT NOT NULL DEFAULT 'box'
        CHECK (icon IN ('box', 'snowflake', 'cup', 'bread', 'bottle', 'tag')),
    created_at TEXT NOT NULL,
    FOREIGN KEY (owner_user_id) REFERENCES users (user_id) ON DELETE CASCADE,
    UNIQUE (owner_user_id, name)
);

CREATE INDEX IF NOT EXISTS idx_shelf_templates_owner
    ON shelf_templates (owner_user_id);