CREATE DATABASE IF NOT EXISTS cloud_billing_ledger;
USE cloud_billing_ledger;

CREATE TABLE IF NOT EXISTS dim_services (
    service_id INT AUTO_INCREMENT PRIMARY KEY,
    provider_name VARCHAR(64) NOT NULL,
    service_name VARCHAR(128) NOT NULL,
    service_category VARCHAR(64) NOT NULL DEFAULT 'Unknown',
    UNIQUE KEY uq_provider_service (provider_name, service_name) 
);

CREATE TABLE IF NOT EXISTS dim_regions (
    region_id INT AUTO_INCREMENT PRIMARY KEY,
    region_code VARCHAR(64) NOT NULL UNIQUE,
    cloud_provider VARCHAR(64) NOT NULL DEFAULT 'Unknown'
);

CREATE TABLE IF NOT EXISTS etl_runs (
    run_id VARCHAR(64) PRIMARY KEY,
    source_file VARCHAR(255) NOT NULL,
    started_at DATETIME NOT NULL,
    finished_at DATETIME NULL,
    rows_read INT NOT NULL DEFAULT 0,
    rows_loaded INT NOT NULL DEFAULT 0,
    rows_quarantined INT NOT NULL DEFAULT 0,
    status ENUM('running', 'success', 'failed') NOT NULL DEFAULT 'running'
);

CREATE TABLE IF NOT EXISTS fact_usage_events (
    event_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_key VARCHAR(128) NOT NULL UNIQUE,
    run_id VARCHAR(64) NOT NULL,
    service_id INT NOT NULL,
    region_id INT NOT NULL,
    charge_period_start DATETIME NOT NULL,
    charge_category VARCHAR(32) NOT NULL,
    billing_currency CHAR(3) NOT NULL DEFAULT 'USD',
    consumed_quantity DECIMAL(20, 6) NOT NULL DEFAULT 0,
    billed_cost DECIMAL(16, 6) NOT NULL DEFAULT 0,
    effective_cost DECIMAL(16, 6) NOT NULL DEFAULT 0,
    INDEX idx_fact_period_service (charge_period_start, service_id),
    INDEX idx_fact_region (region_id),
    CONSTRAINT fk_fact_service FOREIGN KEY (service_id) REFERENCES dim_services(service_id),
    CONSTRAINT fk_fact_region FOREIGN KEY (region_id) REFERENCES dim_regions(region_id),
    CONSTRAINT fk_fact_run FOREIGN KEY (run_id) REFERENCES etl_runs(run_id)
);