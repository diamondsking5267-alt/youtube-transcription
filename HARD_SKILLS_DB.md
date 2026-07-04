# HARD_SKILLS_DB: Промышленные воркфлоу и промты

## 1. n8n Workflow Templates

### Workflow 1: Transcript Cleaning Pipeline
```
Trigger: Cron (daily 09:00)
  → Google Sheets (read topics)
    → HTTP Request (Python API: /api/clean)
      → Switch (route by quality_score)
        → High (>0.7) → Process
        → Low (<0.7) → Manual Review
          → Process
            → PostgreSQL (store)
              → Telegram (notification)
```

**Конфиг ноды Clean:**
```json
{
  "method": "POST",
  "url": "http://localhost:8000/api/clean",
  "body": {
    "text": "={{ $json.raw_text }}",
    "source_type": "transcript"
  },
  "timeout": 30000,
  "retry": {
    "maxRetries": 3,
    "retryInterval": 2000
  }
}
```

### Workflow 2: AI Classification & Routing
```
Trigger: Webhook (incoming content)
  → HTTP Request (Gemini API: classify)
    → Switch (route by classification.category)
      → technical → Technical Docs Workflow
      → workflow → Workflow Docs Workflow
      → reference → Reference Docs Workflow
      → prompt → Prompt Library Workflow
```

**Промт для классификации:**
```
You are a content classifier. Analyze the input and return JSON:

{
  "category": "technical|workflow|reference|prompt",
  "topics": ["topic1", "topic2"],
  "quality_score": 0.0-1.0,
  "action_required": "process|review|archive"
}

Content: {{ $json.text }}

Return ONLY valid JSON, no explanations.
```

### Workflow 3: Content Generation Pipeline
```
Trigger: PostgreSQL (new approved content)
  → HTTP Request (Gemini API: generate)
    → Switch (output format)
      → Markdown → Obsidian Writer
      → Code → GitHub Gist
      → Slide Deck → Google Slides
    → PostgreSQL (update status)
    → Telegram (publish notification)
```

**Промт для генерации:**
```
You are a technical writer. Transform this content into {{ $json.format }}:

CONTENT: {{ $json.content }}

REQUIREMENTS:
1. Structure with clear headings
2. Include code examples if applicable
3. Add practical tips
4. Keep language technical, no marketing fluff

Return in {{ $json.format }} format.
```

### Workflow 4: Human-in-the-Loop Review
```
Trigger: PostgreSQL (status = 'pending_review')
  → Telegram (send for review with approve/reject buttons)
    → Wait (webhook response)
      → If approved → Publish
      → If rejected → Archive with feedback
```

**Telegram message format:**
```
📝 NEW CONTENT FOR REVIEW

Title: {{ $json.title }}
Category: {{ $json.category }}
Quality: {{ $json.quality_score }}

Preview:
{{ $json.preview }}

[APPROVE] [REJECT] [EDIT]
```

---

## 2. Python API Endpoints

### POST /api/clean
```python
@app.post("/api/clean")
async def clean_transcript(request: CleanRequest):
    """Очистка транскрипта от мета-мусора."""
    result = clean_transcript(request.text)
    
    # Сохранение в БД
    await db.execute(
        """INSERT INTO source_pool 
           (file_name, raw_length, clean_length, quality_score, status)
           VALUES ($1, $2, $3, $4, 'processed')""",
        request.file_name,
        result["original_length"],
        result["cleaned_length"],
        calculate_quality_score(result)
    )
    
    return {"clean_text": result["clean_text"], "metrics": result}
```

### POST /api/classify
```python
@app.post("/api/classify")
async def classify_content(request: ClassifyRequest):
    """Классификация контента через Gemini."""
    # Анонимизация PII
    anonymized_text = anonymize_pii(request.text)
    
    # Классификация
    classification = gemini_client.classify(anonymized_text)
    
    # Сохранение
    await db.execute(
        """INSERT INTO processed_content 
           (source_id, title, content, content_type, classification, status)
           VALUES ($1, $2, $3, $4, $5, 'pending_review')""",
        request.source_id,
        request.title,
        request.text,
        classification["category"],
        json.dumps(classification)
    )
    
    return classification
```

### POST /api/generate
```python
@app.post("/api/generate")
async def generate_content(request: GenerateRequest):
    """Генерация контента в нужном формате."""
    prompt = build_generation_prompt(
        content=request.content,
        format=request.output_format,
        style=request.style
    )
    
    generated = gemini_client.generate(prompt, max_tokens=4096)
    
    # Сохранение результата
    result_id = await save_generated_content(
        source_id=request.source_id,
        content=generated,
        format=request.output_format
    )
    
    return {"id": result_id, "content": generated}
```

---

## 3. Промты промышленного уровня (C.A.R.E. формат)

### Промпт 1: Аналитик (извлечение Hard Skills)
```
CONTEXT: You are a technical analyst extracting hard skills from transcripts.
The content contains real engineering workflows, not marketing material.

ACTION: Extract the following from the transcript:
1. Technical stack (APIs, tools, frameworks)
2. Configuration snippets (JSON, YAML, shell commands)
3. Workflow patterns (step-by-step procedures)
4. Integration points (how tools connect)
5. Security considerations
6. Error handling patterns

RESULT: Return structured JSON:
{
  "technical_stack": ["tool1", "tool2"],
  "configurations": [{"type": "json|yaml|shell", "content": "..."}],
  "workflows": [{"name": "...", "steps": ["step1", "step2"]}],
  "integrations": [{"from": "...", "to": "...", "method": "..."}],
  "security": ["consideration1", "consideration2"],
  "error_handling": ["pattern1", "pattern2"]
}

EXAMPLES:
Input: "We use n8n with PostgreSQL and Gemini API"
Output: {
  "technical_stack": ["n8n", "PostgreSQL", "Google Gemini API"],
  "configurations": [{"type": "yaml", "content": "services:\n  n8n:\n    image: n8nio/n8n:latest"}],
  "workflows": [{"name": "Content Pipeline", "steps": ["Trigger", "Clean", "Classify", "Store"]}],
  "integrations": [{"from": "n8n", "to": "Gemini", "method": "HTTP Request"}],
  "security": ["API keys in .env", "Rate limiting on API calls"],
  "error_handling": ["Retry on 429/500/502/503", "Fallback to manual review"]
}

RULES:
- Extract ONLY technical facts, no marketing fluff
- Include actual code/config snippets when present
- Do NOT hallucinate tools or configurations not mentioned
- Preserve original syntax in code blocks
- If unclear, mark as "needs_verification"

TRANSCRIPT:
{{ $json.clean_text }}
```

### Промпт 2: Методолог (ТЗ для слайдов)
```
CONTEXT: You are creating technical documentation for a 3-day AI course.
The audience is technical professionals, not beginners.
Content comes from the Content Factory's own automation stack.

ACTION: Transform the technical data into slide structure:
1. Day 1: Infrastructure & Security (VPN, API, Auth)
2. Day 2: Automation & Workflows (n8n, Python, AI)
3. Day 3: Practice & MVP (Build real systems)

RESULT: Return structured JSON:
{
  "day": 1|2|3,
  "blocks": [
    {
      "title": "Block Title",
      "slides": ["Slide 1 content", "Slide 2 content"],
      "demo": "What to demonstrate live",
      "practice": "Hands-on exercise",
      "tools_required": ["tool1", "tool2"]
    }
  ]
}

EXAMPLES:
Input: VLESS + 3X-UI setup instructions
Output: {
  "day": 1,
  "blocks": [{
    "title": "VPN Infrastructure",
    "slides": ["VLESS protocol overview", "3X-UI server setup", "sing-box client config"],
    "demo": "Live setup of VLESS on VPS",
    "practice": "Configure sing-box client",
    "tools_required": ["3X-UI", "sing-box", "VPS"]
  }]
}

RULES:
- Use ONLY technical content from source
- Include actual commands and configs
- No "infobusiness" content
- Focus on practical implementation
- Include security considerations in each block

TECHNICAL DATA:
{{ $json.content }}
```

### Промпт 3: Генератор документа
```
CONTEXT: You are generating technical documentation.
Output format: Markdown with YAML frontmatter.

ACTION: Create a structured document with:
1. Metadata (type, tags, date)
2. Overview (1-2 sentences)
3. Technical Details (configs, commands)
4. Step-by-step Guide
5. Troubleshooting
6. References

RESULT: Return Markdown document:
---
type: technical_guide
tags: [n8n, automation, ai]
date: {{ date }}
---

# Document Title

## Overview
Brief description.

## Technical Stack
- Tool 1: Purpose
- Tool 2: Purpose

## Setup
```bash
# Commands here
```

## Configuration
```json
// Config here
```

## Troubleshooting
- Issue → Solution

## References
- Source 1

RULES:
- Use technical language, no marketing
- Include actual code/configs
- Test all commands mentally
- Include error handling
- Reference official documentation

CONTENT:
{{ $json.content }}
```

### Промпт 4: Классификатор
```
CONTEXT: Content classifier for the Content Factory pipeline.

ACTION: Classify incoming content by type and quality.

RESULT: Return JSON:
{
  "category": "technical|workflow|reference|prompt|template",
  "subcategory": "specific category",
  "topics": ["topic1", "topic2"],
  "quality_score": 0.0-1.0,
  "complexity": "beginner|intermediate|advanced",
  "action": "process|review|archive",
  "tags": ["tag1", "tag2"]
}

SCORING CRITERIA:
- 0.9-1.0: Production-ready, no edits needed
- 0.7-0.8: Good quality, minor edits needed
- 0.5-0.6: Needs significant work
- 0.3-0.4: Partially useful, heavy editing needed
- 0.0-0.2: Not useful, archive or discard

CONTENT:
{{ $json.text }}
```

---

## 4. SQL Queries для мониторинга

### Ежедневный отчет
```sql
-- Количество обработанных источников за день
SELECT 
    DATE(created_at) as date,
    COUNT(*) as sources_processed,
    AVG(quality_score) as avg_quality,
    SUM(clean_length - raw_length) as bytes_saved
FROM source_pool
WHERE DATE(created_at) = CURRENT_DATE
GROUP BY DATE(created_at);
```

### Стоимость API
```sql
-- Стоимость API за неделю
SELECT 
    DATE(created_at) as date,
    api_provider,
    SUM(tokens_input + tokens_output) as total_tokens,
    SUM(cost_usd) as total_cost
FROM api_usage
WHERE created_at > NOW() - INTERVAL '7 days'
GROUP BY DATE(created_at), api_provider
ORDER BY date DESC;
```

### Качество контента
```sql
-- Распределение quality_score
SELECT 
    CASE 
        WHEN quality_score >= 0.9 THEN 'excellent'
        WHEN quality_score >= 0.7 THEN 'good'
        WHEN quality_score >= 0.5 THEN 'needs_work'
        ELSE 'poor'
    END as quality_tier,
    COUNT(*) as count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as percentage
FROM source_pool
WHERE status = 'processed'
GROUP BY quality_tier;
```

### Топ ошибок API
```sql
-- Частые ошибки API
SELECT 
    error_message,
    COUNT(*) as occurrences,
    MAX(created_at) as last_seen
FROM workflow_logs
WHERE status = 'error'
GROUP BY error_message
ORDER BY occurrences DESC
LIMIT 10;
```

---

## 5. Docker Compose для development

```yaml
version: '3.8'

services:
  n8n:
    image: n8nio/n8n:latest
    ports:
      - "5678:5678"
    environment:
      - N8N_BASIC_AUTH_ACTIVE=true
      - N8N_BASIC_AUTH_USER=admin
      - N8N_BASIC_AUTH_PASSWORD=admin
      - DB_TYPE=postgresdb
      - DB_POSTGRESDB_HOST=postgres
      - DB_POSTGRESDB_PORT=5432
      - DB_POSTGRESDB_DATABASE=n8n
      - DB_POSTGRESDB_USER=n8n
      - DB_POSTGRESDB_PASSWORD=n8n_password
    volumes:
      - n8n_data:/home/node/.n8n
    depends_on:
      - postgres
    restart: unless-stopped

  postgres:
    image: postgres:16-alpine
    environment:
      - POSTGRES_DB=n8n
      - POSTGRES_USER=n8n
      - POSTGRES_PASSWORD=n8n_password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  content-api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - GEMINI_API_KEY=${GEMINI_API_KEY}
      - DATABASE_URL=postgresql://n8n:n8n_password@postgres:5432/n8n
    depends_on:
      - postgres
    restart: unless-stopped

volumes:
  n8n_data:
  postgres_data:
```

---

## 6. API Rate Limits и Error Handling

### Google AI Studio (Gemini)
```
Free tier: 1000 requests/day
Rate limit: 15 requests/minute
Token limit: 1M tokens (Gemini 1.5 Pro)

Error handling:
- 429: Rate limit exceeded → Wait 60s, retry
- 400: Invalid request → Check payload
- 401: Unauthorized → Check API key
- 500: Server error → Retry with exponential backoff
- 503: Service unavailable → Retry after 30s
```

### Retry Logic (n8n)
```json
{
  "retry": {
    "maxRetries": 3,
    "retryInterval": 1000,
    "retryOn": [429, 500, 502, 503, 504],
    "exponentialBackoff": true
  }
}
```

### Python Retry Decorator
```python
import time
from functools import wraps

def retry(max_retries=3, delay=1, backoff=2):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            retries = 0
            while retries < max_retries:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    retries += 1
                    if retries == max_retries:
                        raise e
                    time.sleep(delay * (backoff ** (retries - 1)))
            return None
        return wrapper
    return decorator
```
