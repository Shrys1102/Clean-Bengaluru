-- Migration 006: Municipal Wards, Teams, Assignments & Cleanup Verification (MySQL 8.4 compatible)
USE clean_bengaluru;

CREATE TABLE IF NOT EXISTS municipal_wards (
  ward_id VARCHAR(64) PRIMARY KEY,
  ward_name VARCHAR(120) NOT NULL,
  zone_name VARCHAR(120) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS municipal_teams (
  team_id VARCHAR(64) PRIMARY KEY,
  team_name VARCHAR(120) NOT NULL,
  ward_id VARCHAR(64) NULL,
  supervisor_name VARCHAR(120) NULL,
  contact_phone VARCHAR(24) NULL,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT teams_ward_fk FOREIGN KEY (ward_id) REFERENCES municipal_wards(ward_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS incident_assignments (
  assignment_id VARCHAR(64) PRIMARY KEY,
  case_id VARCHAR(32) NOT NULL,
  team_id VARCHAR(64) NOT NULL,
  ward_id VARCHAR(64) NULL,
  priority ENUM('low', 'normal', 'high', 'urgent') NOT NULL DEFAULT 'normal',
  officer_notes TEXT NULL,
  assigned_by CHAR(36) NULL,
  assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX assign_case_idx (case_id),
  INDEX assign_team_idx (team_id)
);

CREATE TABLE IF NOT EXISTS cleanup_verifications (
  verification_id VARCHAR(64) PRIMARY KEY,
  case_id VARCHAR(32) NOT NULL,
  team_id VARCHAR(64) NULL,
  before_evidence_url VARCHAR(500) NULL,
  after_evidence_url VARCHAR(500) NOT NULL,
  cleanup_notes TEXT NULL,
  verified_by CHAR(36) NULL,
  verified_status ENUM('awaiting_verification', 'verified_resolved', 'reopened') NOT NULL DEFAULT 'awaiting_verification',
  latitude DECIMAL(9,6) NULL,
  longitude DECIMAL(9,6) NULL,
  submitted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  verified_at TIMESTAMP NULL,
  INDEX cleanup_case_idx (case_id)
);

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'ward_id');
SET @sql = IF(@col = 0, 'ALTER TABLE reports ADD COLUMN ward_id VARCHAR(64) NULL', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'assigned_team_id');
SET @sql = IF(@col = 0, 'ALTER TABLE reports ADD COLUMN assigned_team_id VARCHAR(64) NULL', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
