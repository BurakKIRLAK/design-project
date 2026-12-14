SELECT user_id, username, hashed_password, role
FROM users
WHERE username = ?;