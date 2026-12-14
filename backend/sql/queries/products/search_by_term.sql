SELECT product_id, shelf_number, name, barcode, expiration_date, pos_x, pos_y
FROM products
WHERE supermarket_id = ?
  AND (LOWER(name) LIKE ? ESCAPE '\' OR barcode LIKE ? ESCAPE '\')
ORDER BY name ASC;