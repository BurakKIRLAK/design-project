UPDATE store_fixtures
SET fixture_type = ?, label = ?, x = ?, y = ?, width = ?, height = ?, rotation = ?, open_side = ?
WHERE supermarket_id = ? AND fixture_id = ?;