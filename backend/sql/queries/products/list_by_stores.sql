SELECT product_id, supermarket_id, shelf_number, name, barcode, expiration_date, pos_x, pos_y
FROM products
WHERE supermarket_id IN ({placeholders})
ORDER BY name ASC;