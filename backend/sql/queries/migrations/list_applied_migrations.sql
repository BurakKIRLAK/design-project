SELECT version, filename, checksum, applied_at
FROM schema_migrations
ORDER BY version ASC;