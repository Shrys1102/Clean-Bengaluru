-- Migration 005: Bus Camera Registry, HMAC Auth, Video Jobs, Observations & Camera Incidents (MySQL 8.4 compatible)
USE clean_bengaluru;

CREATE TABLE IF NOT EXISTS cameras (
  camera_id VARCHAR(64) PRIMARY KEY,
  camera_name VARCHAR(120) NOT NULL,
  transport_operator ENUM('BMTC', 'KSRTC', 'TEST_DEMO') NOT NULL DEFAULT 'BMTC',
  bus_registration_number VARCHAR(32) NOT NULL,
  bus_identifier VARCHAR(64) NOT NULL,
  camera_identifier VARCHAR(64) NOT NULL,
  camera_type VARCHAR(64) NOT NULL DEFAULT 'roadside_dashcam',
  mounting_position VARCHAR(64) NOT NULL DEFAULT 'front_left_curb',
  route_id VARCHAR(64) NOT NULL,
  route_name VARCHAR(160) NULL,
  ward_id VARCHAR(64) NULL,
  status ENUM('active', 'inactive', 'offline', 'maintenance', 'disabled', 'simulated') NOT NULL DEFAULT 'active',
  secret_hash VARCHAR(128) NOT NULL,
  secret_encrypted VARCHAR(255) NOT NULL,
  last_heartbeat TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX cameras_status_idx (status),
  INDEX cameras_route_idx (route_id)
);

CREATE TABLE IF NOT EXISTS camera_nonces (
  camera_id VARCHAR(64) NOT NULL,
  nonce VARCHAR(128) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (camera_id, nonce),
  CONSTRAINT camera_nonces_fk FOREIGN KEY (camera_id) REFERENCES cameras(camera_id) ON DELETE CASCADE,
  INDEX camera_nonces_created_idx (created_at)
);

CREATE TABLE IF NOT EXISTS camera_telemetry (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  camera_id VARCHAR(64) NOT NULL,
  latitude DECIMAL(9,6) NOT NULL,
  longitude DECIMAL(9,6) NOT NULL,
  accuracy FLOAT NULL,
  speed FLOAT NULL,
  heading FLOAT NULL,
  telemetry_timestamp TIMESTAMP NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT camera_telemetry_fk FOREIGN KEY (camera_id) REFERENCES cameras(camera_id) ON DELETE CASCADE,
  INDEX camera_telemetry_ts_idx (camera_id, telemetry_timestamp)
);

CREATE TABLE IF NOT EXISTS uploaded_videos (
  video_id VARCHAR(64) PRIMARY KEY,
  camera_id VARCHAR(64) NULL,
  original_filename VARCHAR(255) NOT NULL,
  stored_filename VARCHAR(255) NOT NULL,
  content_type VARCHAR(64) NOT NULL,
  size_bytes BIGINT UNSIGNED NOT NULL,
  duration_sec FLOAT NOT NULL DEFAULT 0,
  width INT UNSIGNED NOT NULL DEFAULT 0,
  height INT UNSIGNED NOT NULL DEFAULT 0,
  fps FLOAT NOT NULL DEFAULT 0,
  frame_count INT UNSIGNED NOT NULL DEFAULT 0,
  location_source VARCHAR(32) NOT NULL DEFAULT 'unlocated',
  manual_location_label VARCHAR(240) NULL,
  manual_latitude DECIMAL(9,6) NULL,
  manual_longitude DECIMAL(9,6) NULL,
  route_id VARCHAR(64) NULL,
  submitted_by CHAR(36) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uploaded_videos_cam_fk FOREIGN KEY (camera_id) REFERENCES cameras(camera_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS video_processing_jobs (
  job_id VARCHAR(64) PRIMARY KEY,
  source_type VARCHAR(32) NOT NULL DEFAULT 'uploaded_video',
  camera_id VARCHAR(64) NULL,
  uploaded_video_id VARCHAR(64) NULL,
  submitted_by CHAR(36) NULL,
  status ENUM('queued', 'validating', 'processing', 'consolidating', 'completed', 'failed', 'cancelled') NOT NULL DEFAULT 'queued',
  progress_percentage FLOAT NOT NULL DEFAULT 0,
  total_frames INT UNSIGNED NOT NULL DEFAULT 0,
  processed_frames INT UNSIGNED NOT NULL DEFAULT 0,
  detections_count INT UNSIGNED NOT NULL DEFAULT 0,
  incidents_created INT UNSIGNED NOT NULL DEFAULT 0,
  sampling_strategy VARCHAR(32) NOT NULL DEFAULT 'fixed_time',
  sample_interval_sec FLOAT NOT NULL DEFAULT 1.0,
  error_message TEXT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  started_at TIMESTAMP NULL,
  completed_at TIMESTAMP NULL,
  INDEX video_jobs_status_idx (status),
  INDEX video_jobs_camera_idx (camera_id)
);

CREATE TABLE IF NOT EXISTS video_observations (
  observation_id VARCHAR(64) PRIMARY KEY,
  job_id VARCHAR(64) NOT NULL,
  camera_id VARCHAR(64) NULL,
  frame_index INT UNSIGNED NOT NULL,
  timestamp_sec FLOAT NOT NULL,
  latitude DECIMAL(9,6) NULL,
  longitude DECIMAL(9,6) NULL,
  location_accuracy FLOAT NULL,
  location_source VARCHAR(32) NOT NULL DEFAULT 'unlocated',
  telemetry_timestamp TIMESTAMP NULL,
  interpolation_method VARCHAR(32) NULL,
  detected_classes_json TEXT NULL,
  confidence_values_json TEXT NULL,
  density_score TINYINT UNSIGNED NULL,
  severity ENUM('low', 'moderate', 'high', 'critical') NULL,
  evidence_rel_path VARCHAR(500) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT video_obs_job_fk FOREIGN KEY (job_id) REFERENCES video_processing_jobs(job_id) ON DELETE CASCADE,
  INDEX video_obs_job_idx (job_id, frame_index)
);

CREATE TABLE IF NOT EXISTS camera_incidents (
  incident_id VARCHAR(64) PRIMARY KEY,
  case_id VARCHAR(32) NULL,
  job_id VARCHAR(64) NULL,
  camera_id VARCHAR(64) NULL,
  first_seen_at FLOAT NOT NULL DEFAULT 0,
  last_seen_at FLOAT NOT NULL DEFAULT 0,
  observation_count INT UNSIGNED NOT NULL DEFAULT 1,
  location_label VARCHAR(240) NOT NULL,
  latitude DECIMAL(9,6) NULL,
  longitude DECIMAL(9,6) NULL,
  location_source VARCHAR(32) NOT NULL DEFAULT 'unlocated',
  dominant_waste_category VARCHAR(80) NOT NULL DEFAULT 'roadside_garbage',
  max_density TINYINT UNSIGNED NOT NULL DEFAULT 0,
  average_density FLOAT NOT NULL DEFAULT 0,
  severity ENUM('low', 'moderate', 'high', 'critical') NOT NULL DEFAULT 'low',
  status VARCHAR(32) NOT NULL DEFAULT 'submitted',
  best_evidence_rel_path VARCHAR(500) NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX camera_incidents_cam_idx (camera_id),
  INDEX camera_incidents_case_idx (case_id)
);

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'camera_id');
SET @sql = IF(@col = 0, 'ALTER TABLE reports ADD COLUMN camera_id VARCHAR(64) NULL', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'video_job_id');
SET @sql = IF(@col = 0, 'ALTER TABLE reports ADD COLUMN video_job_id VARCHAR(64) NULL', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col = (SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'reports' AND COLUMN_NAME = 'incident_id');
SET @sql = IF(@col = 0, 'ALTER TABLE reports ADD COLUMN incident_id VARCHAR(64) NULL', 'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
