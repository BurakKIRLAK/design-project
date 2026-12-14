SELECT supermarket_id, shelf_number, label, x, y, width, height, shape, rotation
FROM shelves
WHERE supermarket_id IN ({placeholders})
ORDER BY shelf_number ASC;