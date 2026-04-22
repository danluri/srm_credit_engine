-- ============================================================================
-- SRM Credit Engine — DDL reference script
-- ----------------------------------------------------------------------------
-- This file documents the target schema for audit/DBA review. At runtime the
-- schema is created by Alembic migrations (see backend/migrations/versions/);
-- this script is kept in sync manually. docker-compose mounts it as an
-- init script so a fresh PG container boots with the schema ready even if
-- the application has not run alembic yet.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Alembic version tracking ----------------------------------------------------

CREATE TABLE IF NOT EXISTS alembic_version (
    version_num VARCHAR(32) NOT NULL
);

INSERT INTO alembic_version (version_num) VALUES ('20260417_01')
ON CONFLICT DO NOTHING;

-- Reference tables ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS currencies (
    code       CHAR(3) PRIMARY KEY,
    name       VARCHAR(80) NOT NULL,
    exponent   INTEGER NOT NULL DEFAULT 2
);

INSERT INTO currencies (code, name, exponent) VALUES
    ('BRL', 'Brazilian Real', 2),
    ('USD', 'US Dollar', 2),
    ('EUR', 'Euro', 2)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS receivable_types (
    code            VARCHAR(50) PRIMARY KEY,
    name            VARCHAR(120) NOT NULL,
    monthly_spread  NUMERIC(10, 6) NOT NULL CHECK (monthly_spread >= 0),
    description     VARCHAR(500) NOT NULL DEFAULT ''
);

INSERT INTO receivable_types (code, name, monthly_spread, description) VALUES
    ('DUPLICATA_MERCANTIL', 'Duplicata Mercantil', 0.015, 'Trade-based commercial receivable'),
    ('CHEQUE_PRE_DATADO',    'Cheque Pré-datado',   0.025, 'Post-dated personal/business cheque'),
    ('CONTRATO_MUTUO',       'Contrato de Mútuo',   0.035, 'Bilateral private loan contract')
ON CONFLICT (code) DO NOTHING;

-- Seed assignors --------------------------------------------------------------

-- Master tables ---------------------------------------------------------------

CREATE TABLE IF NOT EXISTS assignors (
    id         UUID PRIMARY KEY,
    legal_name VARCHAR(200) NOT NULL,
    tax_id     VARCHAR(30) NOT NULL UNIQUE,
    country    CHAR(2) NOT NULL DEFAULT 'BR',
    is_active  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL
);

-- FX rates --------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS exchange_rates (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    base_currency  CHAR(3) NOT NULL REFERENCES currencies(code),
    quote_currency CHAR(3) NOT NULL REFERENCES currencies(code),
    rate           NUMERIC(20, 8) NOT NULL CHECK (rate > 0),
    quoted_at      TIMESTAMPTZ NOT NULL,
    source         VARCHAR(50) NOT NULL DEFAULT 'manual',
    CHECK (base_currency <> quote_currency)
);

CREATE INDEX IF NOT EXISTS ix_exchange_rates_pair_time
    ON exchange_rates (base_currency, quote_currency, quoted_at DESC);

-- Seed exchange rates ---------------------------------------------------------

INSERT INTO exchange_rates (base_currency, quote_currency, rate, quoted_at, source) VALUES
    ('USD', 'BRL', 5.25, NOW(), 'seed')
ON CONFLICT DO NOTHING;

-- Transactions ----------------------------------------------------------------

CREATE TABLE IF NOT EXISTS transactions (
    id                   UUID PRIMARY KEY,
    assignor_id          UUID NOT NULL REFERENCES assignors(id),
    settlement_currency  CHAR(3) NOT NULL REFERENCES currencies(code),
    status               VARCHAR(20) NOT NULL CHECK (status IN ('PENDING','SETTLED','CANCELLED')),
    total_face_value     NUMERIC(20, 4) NOT NULL,
    total_present_value  NUMERIC(20, 4) NOT NULL,
    total_discount       NUMERIC(20, 4) NOT NULL,
    requested_at         TIMESTAMPTZ NOT NULL,
    settled_at           TIMESTAMPTZ,
    cancelled_at         TIMESTAMPTZ,
    cancellation_reason  VARCHAR(500) NOT NULL DEFAULT '',
    version              INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS ix_transactions_requested_at ON transactions (requested_at DESC);
CREATE INDEX IF NOT EXISTS ix_transactions_assignor     ON transactions (assignor_id);

CREATE TABLE IF NOT EXISTS transaction_lines (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transaction_id         UUID NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
    receivable_id          UUID NOT NULL UNIQUE,
    face_value_amount      NUMERIC(20, 4) NOT NULL,
    face_value_currency    CHAR(3) NOT NULL REFERENCES currencies(code),
    present_value_amount   NUMERIC(20, 4) NOT NULL,
    present_value_currency CHAR(3) NOT NULL REFERENCES currencies(code),
    discount_amount        NUMERIC(20, 4) NOT NULL,
    discount_currency      CHAR(3) NOT NULL REFERENCES currencies(code),
    effective_monthly_rate NUMERIC(10, 6) NOT NULL,
    applied_exchange_rate  NUMERIC(20, 8)
);

-- Seed a sample assignor so the first-run demo has data ----------------------

INSERT INTO assignors (id, legal_name, tax_id, country, is_active, created_at) VALUES
    ('11111111-1111-1111-1111-111111111111', 'Acme Indústria LTDA',  '00.000.000/0001-00', 'BR', TRUE, NOW()),
    ('22222222-2222-2222-2222-222222222222', 'Beta Exportadora S.A.', '11.111.111/0001-11', 'BR', TRUE, NOW())
ON CONFLICT DO NOTHING;

INSERT INTO exchange_rates (base_currency, quote_currency, rate, quoted_at, source) VALUES
    ('USD', 'BRL', 5.12, NOW(), 'seed'),
    ('EUR', 'BRL', 5.48, NOW(), 'seed')
ON CONFLICT DO NOTHING;
