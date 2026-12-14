UPDATE shelves
SET label = ?, x = ?, y = ?, width = ?, height = ?, shape = ?, rotation = ?
WHERE supermarket_id = ? AND shelf_number = ?;