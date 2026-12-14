SELECT fixture_id, supermarket_id, fixture_type, label, x, y, width, height, rotation, open_side
FROM store_fixtures
WHERE supermarket_id = ?
ORDER BY fixture_id ASC;