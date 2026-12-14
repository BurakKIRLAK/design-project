UPDATE products
SET shelf_number = ?, name = ?, barcode = ?, expiration_date = ?, pos_x = ?, pos_y = ?
WHERE supermarket_id = ? AND product_id = ?;