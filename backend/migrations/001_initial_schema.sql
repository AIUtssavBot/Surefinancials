-- Initial database schema for Fin-Insight Platform

-- Create statements table
CREATE TABLE IF NOT EXISTS statements (
    id VARCHAR(100) PRIMARY KEY,
    user_id VARCHAR(100) NOT NULL,
    issuer VARCHAR(100) NOT NULL,
    card_number VARCHAR(20) NOT NULL,
    statement_date DATE NOT NULL,
    due_date DATE,
    total_due NUMERIC(10, 2) NOT NULL,
    min_due NUMERIC(10, 2) NOT NULL,
    reward_points INTEGER DEFAULT 0,
    risk_score INTEGER DEFAULT 5,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index on user_id for faster queries
CREATE INDEX IF NOT EXISTS idx_statements_user_id ON statements(user_id);
CREATE INDEX IF NOT EXISTS idx_statements_date ON statements(statement_date DESC);

-- Create transactions table
CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    statement_id VARCHAR(100) NOT NULL REFERENCES statements(id) ON DELETE CASCADE,
    date DATE NOT NULL,
    description VARCHAR(500) NOT NULL,
    amount NUMERIC(10, 2) NOT NULL,
    category VARCHAR(50) DEFAULT 'Miscellaneous',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for transactions
CREATE INDEX IF NOT EXISTS idx_transactions_statement ON transactions(statement_id);
CREATE INDEX IF NOT EXISTS idx_transactions_date ON transactions(date DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_category ON transactions(category);

-- Create users table (for future authentication)
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(100) PRIMARY KEY,
    email VARCHAR(255) UNIQUE,
    name VARCHAR(255),
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP
);

-- Create analytics table for caching ML results
CREATE TABLE IF NOT EXISTS analytics_cache (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(100) NOT NULL,
    analysis_type VARCHAR(50) NOT NULL,
    result_data JSONB NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_analytics_user ON analytics_cache(user_id);
CREATE INDEX IF NOT EXISTS idx_analytics_type ON analytics_cache(analysis_type);    