SELECT template_id, name, width, height, shape, shelf_type, color, icon
FROM shelf_templates
WHERE template_id = ? AND owner_user_id = ?;