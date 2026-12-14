SELECT template_id, name, width, height, shape, shelf_type, color, icon
FROM shelf_templates
WHERE owner_user_id = ?
ORDER BY created_at ASC, name ASC;