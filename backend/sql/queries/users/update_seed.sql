UPDATE users
SET hashed_password = ?, role = ?
WHERE user_id = ?;