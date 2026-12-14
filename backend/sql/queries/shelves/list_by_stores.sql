SELECT supermarket_id, shelf_number, label, x, y, width, height, shape, rotation, shelf_type, color, icon
FROM shelves
WHERE supermarket_id IN ({placeholders})
ORDER BY shelf_number ASC;