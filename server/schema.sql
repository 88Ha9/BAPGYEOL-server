-- 밥결 MVP MySQL 스키마 (Notion WBS 4.1, 2026-11-23)
-- 시간은 한국 시간(KST)으로 저장한다. 연결 후 SET time_zone = '+09:00'; 를 실행하거나 서버 시간대를 KST로 둔다.

CREATE TABLE users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  name VARCHAR(50) NOT NULL,
  pet_name VARCHAR(20) NULL,
  demo_mode TINYINT(1) NOT NULL DEFAULT 0,  -- 시연용 계정. 연결된 급식기가 사람 앉기·짧은 시간으로 돈다 (2026-12-07)
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE devices (
  id INT AUTO_INCREMENT PRIMARY KEY,
  device_code VARCHAR(32) NOT NULL UNIQUE,
  device_key_hash VARCHAR(255) NOT NULL,
  user_id INT NULL UNIQUE,
  linked_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE feeding_settings (
  device_id INT PRIMARY KEY,
  daily_max_g INT NOT NULL,
  per_meal_g INT NOT NULL,
  min_interval_min INT NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (device_id) REFERENCES devices(id)
);

CREATE TABLE feedings (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  device_id INT NOT NULL,
  local_id VARCHAR(64) NOT NULL,
  trigger_type ENUM('sit','schedule') NOT NULL,
  requested_at DATETIME NOT NULL,
  result ENUM('in_progress','done','rejected','failed') NOT NULL,
  reject_reason ENUM('DAILY_LIMIT','TOO_SOON','EATING','NO_FOOD','DEVICE_ERROR','NOT_CONFIGURED') NULL,
  fail_reason VARCHAR(30) NULL,
  target_g INT NULL,
  tank_before_g INT NULL,
  tank_after_g INT NULL,
  dispensed_g INT NULL,
  eat_started_at DATETIME NULL,
  eat_ended_at DATETIME NULL,
  eaten_g INT NULL,
  left_g INT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_device_local (device_id, local_id),
  KEY idx_device_requested (device_id, requested_at),
  FOREIGN KEY (device_id) REFERENCES devices(id)
);

CREATE TABLE notifications (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  type ENUM('MEAL_DONE','DISPENSE_FAILED') NOT NULL,
  title VARCHAR(100) NOT NULL,
  message VARCHAR(255) NOT NULL,
  feeding_id BIGINT NULL,
  is_read TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_user_read_created (user_id, is_read, created_at),
  FOREIGN KEY (user_id) REFERENCES users(id),
  FOREIGN KEY (feeding_id) REFERENCES feedings(id)
);

CREATE TABLE device_status (
  device_id INT PRIMARY KEY,
  state ENUM('idle','dispensing','eating','retrieving','error') NOT NULL,
  error_code VARCHAR(30) NULL,
  last_seen_at DATETIME NOT NULL,
  FOREIGN KEY (device_id) REFERENCES devices(id)
);

CREATE TABLE sensor_readings (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  device_id INT NOT NULL,
  temperature_c DECIMAL(4,1) NOT NULL,
  humidity_pct DECIMAL(4,1) NOT NULL,
  tank_weight_g INT NOT NULL,
  measured_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_device_measured (device_id, measured_at),
  FOREIGN KEY (device_id) REFERENCES devices(id)
);

CREATE TABLE device_details (
  device_id INT PRIMARY KEY,
  measured_at DATETIME NOT NULL,
  details JSON NOT NULL,          -- 검증한 stm32, motor, power
  received_at DATETIME NOT NULL,
  FOREIGN KEY (device_id) REFERENCES devices(id)
);

CREATE TABLE motor_commands (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  device_id INT NOT NULL,
  action VARCHAR(12) NOT NULL,    -- dispense, retrieve, tray, stop
  args JSON NOT NULL,             -- 검증한 값 (g, dir)
  status ENUM('pending','sent','done','failed','expired','canceled') NOT NULL DEFAULT 'pending',
  result_code VARCHAR(30) NULL,
  created_at DATETIME NOT NULL,
  sent_at DATETIME NULL,
  finished_at DATETIME NULL,
  KEY idx_device_status (device_id, status, id),
  FOREIGN KEY (device_id) REFERENCES devices(id)
);
