UPDATE shelves
SET label = ?, x = ?, y = ?, width = ?, height = ?, shape = ?, rotation = ?, shelf_type = ?, color = ?, icon = ?
WHERE supermarket_id = ? AND shelf_number = ?;