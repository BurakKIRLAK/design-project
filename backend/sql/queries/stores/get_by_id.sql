SELECT supermarket_id, name, location, width, height
FROM supermarkets
WHERE supermarket_id = ? AND owner_user_id = ?;