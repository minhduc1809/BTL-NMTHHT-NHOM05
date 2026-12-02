-- =============================================================================
-- Finance Service Database Initialization Script (G1-07 / G2-04)
-- Database: finance_db | Timezone: UTC (CHK-08)
-- IMPORTANT (CHK-01): tuition_invoices intentionally omits UNIQUE(request_id)
-- so Scenario 5 (Idempotency OFF + Crash-Before-ACK) can create 2 duplicate
-- invoices. Deduplication is enforced conditionally via processed_requests.
-- =============================================================================

SET client_encoding = 'UTF8';
SET TIME ZONE 'UTC';

CREATE TABLE IF NOT EXISTS tuition_invoices (
    invoice_id BIGSERIAL PRIMARY KEY,
    request_id UUID NOT NULL,
    student_id VARCHAR(32) NOT NULL CHECK (char_length(btrim(student_id)) > 0),
    student_name VARCHAR(120) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    credits INT NOT NULL CHECK (credits > 0),
    amount NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    source_mode VARCHAR(10) NOT NULL CHECK (source_mode IN ('SYNC', 'ASYNC')),
    status VARCHAR(32) NOT NULL DEFAULT 'CREATED',
    sent_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tuition_invoices_request_id
    ON tuition_invoices (request_id);

CREATE INDEX IF NOT EXISTS idx_tuition_invoices_processed_at
    ON tuition_invoices (processed_at DESC);

CREATE TABLE IF NOT EXISTS processed_requests (
    request_id UUID PRIMARY KEY,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS finance_processing_logs (
    log_id BIGSERIAL PRIMARY KEY,
    request_id UUID NOT NULL,
    channel VARCHAR(10) NOT NULL CHECK (channel IN ('SYNC', 'ASYNC')),
    redelivered BOOLEAN NOT NULL DEFAULT FALSE,
    retry_attempt INT NOT NULL DEFAULT 0 CHECK (retry_attempt >= 0),
    idempotency_enabled BOOLEAN NOT NULL,
    action_result VARCHAR(40) NOT NULL CHECK (
        action_result IN (
            'PROCESSED',
            'DUPLICATE_SKIPPED',
            'VALIDATION_REJECTED',
            'TRANSIENT_RETRY',
            'CRASH_BEFORE_ACK'
        )
    ),
    error_detail TEXT,
    sent_at TIMESTAMPTZ,
    received_at TIMESTAMPTZ NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL,
    queue_wait_time_ms DOUBLE PRECISION CHECK (queue_wait_time_ms IS NULL OR queue_wait_time_ms >= 0),
    processing_time_ms DOUBLE PRECISION NOT NULL CHECK (processing_time_ms >= 0),
    e2e_latency_ms DOUBLE PRECISION CHECK (e2e_latency_ms IS NULL OR e2e_latency_ms >= 0)
);

CREATE INDEX IF NOT EXISTS idx_finance_logs_request_id
    ON finance_processing_logs (request_id);

CREATE INDEX IF NOT EXISTS idx_finance_logs_processed_at
    ON finance_processing_logs (processed_at DESC);

CREATE TABLE IF NOT EXISTS finance_runtime_config (
    id INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    artificial_delay_ms INT NOT NULL DEFAULT 300 CHECK (artificial_delay_ms BETWEEN 0 AND 15000),
    simulate_crash_before_ack BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    simulate_transient_db_error BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO finance_runtime_config (
    id,
    artificial_delay_ms,
    simulate_crash_before_ack,
    idempotency_enabled,
    simulate_transient_db_error,
    updated_at
)
VALUES (1, 300, FALSE, TRUE, FALSE, NOW())
ON CONFLICT (id) DO NOTHING;
