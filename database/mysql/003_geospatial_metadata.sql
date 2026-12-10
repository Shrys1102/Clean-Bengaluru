-- Migration 003: Add Geospatial & Location Provenance Metadata (MySQL 8.4 compatible, idempotent)
USE clean_bengaluru;

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'location_accuracy');
SET @sql = IF(@col = 0, 'ALTER TABLE reports ADD COLUMN location_accuracy FLOAT NULL', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'location_source');
SET @sql = IF(@col = 0, "ALTER TABLE reports ADD COLUMN location_source VARCHAR(32) NULL DEFAULT 'unspecified'", 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.STATISTICS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND INDEX_NAME = 'reports_lat_lng_idx');
SET @sql = IF(@idx = 0, 'CREATE INDEX reports_lat_lng_idx ON reports (latitude, longitude)', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
