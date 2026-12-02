-- =============================================================================
-- Academic Service Database Initialization Script (G1-07 / G2-04)
-- Database: academic_db | Timezone: UTC (CHK-08)
-- =============================================================================

SET client_encoding = 'UTF8';
SET TIME ZONE 'UTC';

CREATE TABLE IF NOT EXISTS tuition_requests (
    request_id UUID PRIMARY KEY,
    student_id VARCHAR(32) NOT NULL,
    student_name VARCHAR(120) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    credits INT NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    mode VARCHAR(10) NOT NULL CHECK (mode IN ('SYNC', 'ASYNC')),
    status VARCHAR(32) NOT NULL CHECK (
        status IN (
            'PENDING',
            'COMPLETED',
            'QUEUED',
            'TIMEOUT',
            'CONNECTION_REFUSED',
            'HTTP_4XX',
            'HTTP_5XX',
            'PUBLISH_FAILED'
        )
    ),
    sync_retry_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    retry_count INT NOT NULL DEFAULT 0 CHECK (retry_count >= 0),
    http_status_code INT,
    error_code VARCHAR(64),
    error_message TEXT,
    sent_at TIMESTAMPTZ NOT NULL,
    response_received_at TIMESTAMPTZ,
    broker_confirmed_at TIMESTAMPTZ,
    api_response_time_ms DOUBLE PRECISION CHECK (api_response_time_ms IS NULL OR api_response_time_ms >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tuition_requests_sent_at
    ON tuition_requests (sent_at DESC);

CREATE INDEX IF NOT EXISTS idx_tuition_requests_mode_status
    ON tuition_requests (mode, status);

CREATE TABLE IF NOT EXISTS academic_runtime_config (
    id INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    sync_retry_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    sync_max_retries INT NOT NULL DEFAULT 2 CHECK (sync_max_retries BETWEEN 0 AND 5),
    sync_timeout_sec DOUBLE PRECISION NOT NULL DEFAULT 3.0 CHECK (sync_timeout_sec > 0.1 AND sync_timeout_sec <= 30.0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO academic_runtime_config (
    id,
    sync_retry_enabled,
    sync_max_retries,
    sync_timeout_sec,
    updated_at
)
VALUES (1, FALSE, 2, 3.0, NOW())
ON CONFLICT (id) DO NOTHING;
