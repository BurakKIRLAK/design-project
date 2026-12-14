SELECT supermarket_id, name, location, width, height
FROM supermarkets
WHERE owner_user_id = ?
ORDER BY created_at ASC;