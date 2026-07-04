-- ============================================================
-- Content Factory Database Schema
-- PostgreSQL 16 initialization script
-- ============================================================

-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- Table: source_pool
-- Stores raw and processed source materials
-- ============================================================
CREATE TABLE IF NOT EXISTS source_pool (
    id SERIAL PRIMARY KEY,
    file_name VARCHAR(255) NOT NULL,
    file_path TEXT,
    raw_text TEXT,
    clean_text TEXT,
    raw_length INTEGER,
    clean_length INTEGER,
    key_topics JSONB DEFAULT '[]'::jsonb,
    quality_score DECIMAL(3,2) CHECK (quality_score >= 0 AND quality_score <= 1),
    source_type VARCHAR(50) NOT NULL CHECK (source_type IN ('transcript', 'document', 'article', 'manual')),
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'processed', 'archived', 'error')),
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_source_pool_status ON source_pool(status);
CREATE INDEX IF NOT EXISTS idx_source_pool_quality ON source_pool(quality_score);
CREATE INDEX IF NOT EXISTS idx_source_pool_type ON source_pool(source_type);
CREATE INDEX IF NOT EXISTS idx_source_pool_created ON source_pool(created_at);

-- ============================================================
-- Table: processed_content
-- Stores generated and approved content
-- ============================================================
CREATE TABLE IF NOT EXISTS processed_content (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES source_pool(id) ON DELETE SET NULL,
    title VARCHAR(500) NOT NULL,
    content TEXT NOT NULL,
    content_type VARCHAR(50) NOT NULL CHECK (content_type IN ('technical', 'workflow', 'reference', 'prompt', 'template')),
    classification JSONB DEFAULT '{}'::jsonb,
    tags JSONB DEFAULT '[]'::jsonb,
    status VARCHAR(20) DEFAULT 'pending_review' CHECK (status IN ('pending_review', 'approved', 'published', 'revision_needed', 'archived')),
    reviewed_by VARCHAR(100),
    reviewed_at TIMESTAMP,
    published_at TIMESTAMP,
    telegram_message_id INTEGER,
    channel_message_id INTEGER,
    version INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_processed_content_status ON processed_content(status);
CREATE INDEX IF NOT EXISTS idx_processed_content_type ON processed_content(content_type);
CREATE INDEX IF NOT EXISTS idx_processed_content_source ON processed_content(source_id);
CREATE INDEX IF NOT EXISTS idx_processed_content_created ON processed_content(created_at);

-- ============================================================
-- Table: prompts
-- Library of reusable prompts
-- ============================================================
CREATE TABLE IF NOT EXISTS prompts (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    category VARCHAR(100) NOT NULL CHECK (category IN ('classifier', 'processor', 'generator', 'reviewer')),
    description TEXT,
    template TEXT NOT NULL,
    variables JSONB DEFAULT '[]'::jsonb,
    version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT true,
    usage_count INTEGER DEFAULT 0,
    avg_quality_score DECIMAL(3,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_prompts_category ON prompts(category);
CREATE INDEX IF NOT EXISTS idx_prompts_active ON prompts(is_active);

-- ============================================================
-- Table: workflow_logs
-- Audit trail for all workflow executions
-- ============================================================
CREATE TABLE IF NOT EXISTS workflow_logs (
    id SERIAL PRIMARY KEY,
    workflow_id VARCHAR(100) NOT NULL,
    execution_id VARCHAR(100),
    node_name VARCHAR(100),
    status VARCHAR(20) NOT NULL CHECK (status IN ('success', 'error', 'timeout', 'retry')),
    input_data JSONB DEFAULT '{}'::jsonb,
    output_data JSONB DEFAULT '{}'::jsonb,
    error_message TEXT,
    error_stack TEXT,
    duration_ms INTEGER,
    tokens_input INTEGER,
    tokens_output INTEGER,
    api_cost_usd DECIMAL(10,6),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_workflow_logs_status ON workflow_logs(status);
CREATE INDEX IF NOT EXISTS idx_workflow_logs_workflow ON workflow_logs(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_logs_created ON workflow_logs(created_at);

-- ============================================================
-- Table: api_usage
-- Track API consumption and costs
-- ============================================================
CREATE TABLE IF NOT EXISTS api_usage (
    id SERIAL PRIMARY KEY,
    api_provider VARCHAR(50) NOT NULL CHECK (api_provider IN ('google_ai', 'groq', 'anthropic', 'openai')),
    model VARCHAR(100) NOT NULL,
    endpoint VARCHAR(255),
    tokens_input INTEGER DEFAULT 0,
    tokens_output INTEGER DEFAULT 0,
    cost_usd DECIMAL(10,6) DEFAULT 0,
    status VARCHAR(20) CHECK (status IN ('success', 'error', 'rate_limited')),
    error_code INTEGER,
    response_time_ms INTEGER,
    request_id VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_api_usage_provider ON api_usage(api_provider);
CREATE INDEX IF NOT EXISTS idx_api_usage_created ON api_usage(created_at);
CREATE INDEX IF NOT EXISTS idx_api_usage_model ON api_usage(model);

-- ============================================================
-- Table: telegram_messages
-- Track Telegram bot interactions
-- ============================================================
CREATE TABLE IF NOT EXISTS telegram_messages (
    id SERIAL PRIMARY KEY,
    content_id INTEGER REFERENCES processed_content(id) ON DELETE SET NULL,
    message_id INTEGER,
    chat_id BIGINT,
    message_type VARCHAR(50) CHECK (message_type IN ('review_request', 'approval', 'rejection', 'edit_request', 'publication')),
    callback_data VARCHAR(255),
    response_payload JSONB,
    status VARCHAR(20) DEFAULT 'sent' CHECK (status IN ('sent', 'delivered', 'read', 'failed')),
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_telegram_messages_content ON telegram_messages(content_id);
CREATE INDEX IF NOT EXISTS idx_telegram_messages_type ON telegram_messages(message_type);

-- ============================================================
-- Table: schedule
-- Content publishing schedule
-- ============================================================
CREATE TABLE IF NOT EXISTS schedule (
    id SERIAL PRIMARY KEY,
    content_id INTEGER REFERENCES processed_content(id) ON DELETE CASCADE,
    scheduled_at TIMESTAMP NOT NULL,
    published_at TIMESTAMP,
    status VARCHAR(20) DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'publishing', 'published', 'failed', 'cancelled')),
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_schedule_scheduled ON schedule(scheduled_at);
CREATE INDEX IF NOT EXISTS idx_schedule_status ON schedule(status);

-- ============================================================
-- Trigger: Auto-update updated_at timestamp
-- ============================================================
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_source_pool_updated_at
    BEFORE UPDATE ON source_pool
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_processed_content_updated_at
    BEFORE UPDATE ON processed_content
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_prompts_updated_at
    BEFORE UPDATE ON prompts
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ============================================================
-- View: Daily statistics
-- ============================================================
CREATE OR REPLACE VIEW daily_stats AS
SELECT 
    DATE(created_at) as date,
    COUNT(*) as total_sources,
    AVG(quality_score) as avg_quality,
    SUM(clean_length - raw_length) as bytes_saved,
    COUNT(CASE WHEN status = 'processed' THEN 1 END) as processed_count,
    COUNT(CASE WHEN status = 'error' THEN 1 END) as error_count
FROM source_pool
GROUP BY DATE(created_at)
ORDER BY date DESC;

-- ============================================================
-- View: Content pipeline status
-- ============================================================
CREATE OR REPLACE VIEW pipeline_status AS
SELECT 
    status,
    content_type,
    COUNT(*) as count,
    AVG(EXTRACT(EPOCH FROM (COALESCE(reviewed_at, NOW()) - created_at))/3600) as avg_hours_to_review
FROM processed_content
GROUP BY status, content_type;

-- ============================================================
-- View: API cost tracking
-- ============================================================
CREATE OR REPLACE VIEW api_costs AS
SELECT 
    DATE(created_at) as date,
    api_provider,
    model,
    SUM(tokens_input) as total_input_tokens,
    SUM(tokens_output) as total_output_tokens,
    SUM(cost_usd) as total_cost_usd,
    COUNT(*) as request_count
FROM api_usage
GROUP BY DATE(created_at), api_provider, model
ORDER BY date DESC, total_cost_usd DESC;

-- ============================================================
-- Insert default prompts
-- ============================================================
INSERT INTO prompts (name, category, description, template, variables) VALUES
(
    'Content Classifier',
    'classifier',
    'Classifies incoming content by type and quality',
    'You are a content classifier for a technical training platform. Analyze the input and return ONLY valid JSON.

Classification schema:
{
  "category": "technical|workflow|reference|prompt",
  "topics": ["topic1", "topic2"],
  "quality_score": 0.0-1.0,
  "action_required": "process|review|archive",
  "summary": "brief summary in 2-3 sentences"
}

Scoring criteria:
- 0.9-1.0: Production-ready, no edits needed
- 0.7-0.8: Good quality, minor edits needed
- 0.5-0.6: Needs significant work
- 0.3-0.4: Partially useful, heavy editing needed
- 0.0-0.2: Not useful, archive or discard

Content to classify:
{{content}}',
    '["content"]'::jsonb
),
(
    'Technical Post Generator',
    'generator',
    'Generates technical training posts from raw content',
    'You are a technical writer creating training materials for IT professionals.

CONTEXT: 3-day AI course for colleagues. Focus on practical engineering, not marketing.

CONTENT TYPE: {{category}}
TOPICS: {{topics}}

RAW CONTENT:
{{content}}

ACTION: Create a concise training post that:
1. Explains the technical concept clearly
2. Includes actual commands/configs/code
3. Provides practical implementation steps
4. Avoids marketing fluff and "infobusiness" language
5. Uses technical terminology correctly

FORMAT: Return ONLY the post text in Markdown format. No JSON wrapper.

The post should be suitable for Telegram channel publication.',
    '["category", "topics", "content"]'::jsonb
),
(
    'Content Reviewer',
    'reviewer',
    'Reviews and improves generated content',
    'You are a technical editor reviewing a training post.

ORIGINAL CONTENT:
{{content}}

REVIEW CRITERIA:
1. Technical accuracy
2. Practical value
3. Code/config correctness
4. Language clarity
5. No marketing fluff

IMPROVEMENT INSTRUCTIONS:
1. Fix any technical errors
2. Add practical examples if missing
3. Remove unnecessary content
4. Improve structure and readability
5. Ensure consistency with category: {{category}}

Return ONLY the improved post text in Markdown format.',
    '["content", "category"]'::jsonb
)
ON CONFLICT DO NOTHING;
