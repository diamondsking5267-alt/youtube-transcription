# Content Factory Manifest: Промышленная архитектура

## 1. Обзор системы

### Назначение
Автоматизированный пайплайн извлечения, обработки и дистрибуции знаний из транскриптов, документов и внешних источников.

### Тестовый кейс
Курс обучения ИИ для коллег (3 дня) — первый product для обкатки завода.

### Стек 2026
| Компонент | Технология | Назначение |
|-----------|------------|------------|
| Оркестрация | n8n (Self-hosted, Docker) | Визуальные workflow |
| Парсинг | Python 3.11 | Тяжелая обработка текста |
| AI API | Google AI Studio (Gemini 1.5 Pro/Flash) | Генерация, классификация, суммаризация |
| БД | PostgreSQL 16 | Логи, статусы, метаданные |
| Кэш | Redis 7 | Очереди, rate limiting |
| Хранилище | Obsidian + Git | Знания, документация |
| Безопасность | VLESS/3X-UI/sing-box | VPN, прокси |
| Контейнеры | Docker Compose | Деплой, изоляция |

---

## 2. Архитектура n8n

### Главный workflow: Content Factory Pipeline

```
┌─────────────────────────────────────────────────────────────────┐
│                    CONTENT FACTORY PIPELINE                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐  │
│  │  Cron    │───▶│  Read    │───▶│ Clean    │───▶│ Classify │  │
│  │ Trigger  │    │  Source  │    │ Text     │    │ Content  │  │
│  └──────────┘    └──────────┘    └──────────┘    └──────────┘  │
│       │                                               │         │
│       │              ┌──────────────────────────────────┘         │
│       │              ▼                                            │
│       │         ┌──────────┐    ┌──────────┐    ┌──────────┐    │
│       │         │  Route   │───▶│ Process  │───▶│ Store    │    │
│       │         │ By Type  │    │ Content  │    │ Result   │    │
│       │         └──────────┘    └──────────┘    └──────────┘    │
│       │                                               │         │
│       │              ┌──────────────────────────────────┘         │
│       │              ▼                                            │
│       │         ┌──────────┐    ┌──────────┐    ┌──────────┐    │
│       │         │  Human   │───▶│ Approve  │───▶│ Distrib  │    │
│       │         │  Review  │    │ Content  │    │ Content  │    │
│       │         └──────────┘    └──────────┘    └──────────┘    │
│       │                                                          │
│       ▼                                                          │
│  ┌──────────┐                                                    │
│  │  Log     │                                                    │
│  │  Event   │                                                    │
│  └──────────┘                                                    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Детализация нод n8n

#### Нода 1: Cron Trigger
```json
{
  "type": "n8n-nodes-base.cron",
  "parameters": {
    "triggerTimes": {
      "item": [
        {
          "mode": "everyDay",
          "hour": 9,
          "minute": 0
        }
      ]
    }
  },
  "name": "Daily Trigger"
}
```

#### Нода 2: Read Source (Google Sheets)
```json
{
  "type": "n8n-nodes-base.googleSheets",
  "parameters": {
    "operation": "read",
    "sheetId": "YOUR_SPREADSHEET_ID",
    "range": "A:Z",
    "options": {
      "valueRenderMode": "FORMATTED_VALUE"
    }
  },
  "name": "Read Topics"
}
```

#### Нода 3: Clean Text (Python/HTTP Request)
```json
{
  "type": "n8n-nodes-base.httpRequest",
  "parameters": {
    "method": "POST",
    "url": "http://localhost:8000/api/clean",
    "sendBody": true,
    "bodyParameters": {
      "parameters": [
        {
          "name": "text",
          "value": "={{ $json.raw_text }}"
        },
        {
          "name": "source_type",
          "value": "transcript"
        }
      ]
    }
  },
  "name": "Clean Transcript"
}
```

#### Нода 4: Classify Content (Gemini API)
```json
{
  "type": "n8n-nodes-base.httpRequest",
  "parameters": {
    "method": "POST",
    "url": "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent",
    "authentication": "genericCredentialType",
    "genericAuthType": "httpHeaderAuth",
    "sendHeaders": true,
    "headerParameters": {
      "parameters": [
        {
          "name": "x-goog-api-key",
          "value": "={{ $credentials.GOOGLE_AI_STUDIO_API_KEY }}"
        }
      ]
    },
    "sendBody": true,
    "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify({ contents: [{ parts: [{ text: 'Classify this content: ' + $json.clean_text }] }] }) }}"
  },
  "name": "Classify with Gemini"
}
```

#### Нода 5: Route by Type (Switch)
```json
{
  "type": "n8n-nodes-base.switch",
  "parameters": {
    "dataType": "string",
    "value1": "={{ $json.classification }}",
    "rules": {
      "rules": [
        {
          "value2": "technical",
          "output": 0
        },
        {
          "value2": "workflow",
          "output": 1
        },
        {
          "value2": "reference",
          "output": 2
        }
      ]
    }
  },
  "name": "Route by Content Type"
}
```

#### Нода 6: Process Content (Gemini API)
```json
{
  "type": "n8n-nodes-base.httpRequest",
  "parameters": {
    "method": "POST",
    "url": "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent",
    "sendBody": true,
    "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify({ contents: [{ parts: [{ text: 'Process this content into structured format: ' + $json.clean_text }] }] }) }}"
  },
  "name": "Process Content"
}
```

#### Нода 7: Store Result (PostgreSQL)
```json
{
  "type": "n8n-nodes-base.postgres",
  "parameters": {
    "operation": "insert",
    "table": "processed_content",
    "columns": "title, content, classification, source, status, created_at",
    "options": {}
  },
  "name": "Store in PostgreSQL"
}
```

#### Нода 8: Human Review (Wait)
```json
{
  "type": "n8n-nodes-base.wait",
  "parameters": {
    "amount": 1,
    "unit": "hours"
  },
  "name": "Wait for Review"
}
```

#### Нода 9: Approve/Reject (Webhook)
```json
{
  "type": "n8n-nodes-base.webhook",
  "parameters": {
    "httpMethod": "POST",
    "path": "approve-content",
    "responseMode": "onReceived"
  },
  "name": "Approval Webhook"
}
```

#### Нода 10: Distribute (Telegram/Email)
```json
{
  "type": "n8n-nodes-base.telegram",
  "parameters": {
    "chatId": "YOUR_CHAT_ID",
    "text": "={{ $json.approved_content }}",
    "additionalFields": {
      "parse_mode": "Markdown"
    }
  },
  "name": "Send to Telegram"
}
```

---

## 3. Схема базы данных

### Таблица: source_pool
```sql
CREATE TABLE source_pool (
    id SERIAL PRIMARY KEY,
    file_name VARCHAR(255) NOT NULL,
    file_path TEXT,
    raw_length INTEGER,
    clean_length INTEGER,
    key_topics JSONB,
    quality_score DECIMAL(3,2),
    source_type VARCHAR(50), -- transcript, document, article
    status VARCHAR(20) DEFAULT 'pending', -- pending, processed, archived
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_source_pool_status ON source_pool(status);
CREATE INDEX idx_source_pool_quality ON source_pool(quality_score);
```

### Таблица: processed_content
```sql
CREATE TABLE processed_content (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES source_pool(id),
    title VARCHAR(500),
    content TEXT,
    content_type VARCHAR(50), -- technical, workflow, reference, prompt
    classification JSONB,
    tags JSONB,
    status VARCHAR(20) DEFAULT 'pending_review', -- pending_review, approved, published, archived
    reviewed_by VARCHAR(100),
    reviewed_at TIMESTAMP,
    published_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_processed_content_status ON processed_content(status);
CREATE INDEX idx_processed_content_type ON processed_content(content_type);
```

### Таблица: prompts
```sql
CREATE TABLE prompts (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    category VARCHAR(100), -- classifier, processor, generator
    template TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_prompts_category ON prompts(category);
```

### Таблица: workflow_logs
```sql
CREATE TABLE workflow_logs (
    id SERIAL PRIMARY KEY,
    workflow_id VARCHAR(100),
    node_name VARCHAR(100),
    status VARCHAR(20), -- success, error, timeout
    input_data JSONB,
    output_data JSONB,
    error_message TEXT,
    duration_ms INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_workflow_logs_status ON workflow_logs(status);
CREATE INDEX idx_workflow_logs_created ON workflow_logs(created_at);
```

### Таблица: api_usage
```sql
CREATE TABLE api_usage (
    id SERIAL PRIMARY KEY,
    api_provider VARCHAR(50), -- google_ai, groq, anthropic
    model VARCHAR(100),
    tokens_input INTEGER,
    tokens_output INTEGER,
    cost_usd DECIMAL(10,6),
    status VARCHAR(20),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_api_usage_provider ON api_usage(api_provider);
CREATE INDEX idx_api_usage_created ON api_usage(created_at);
```

---

## 4. Python-скрипты

### Скрипт очистки транскриптов
```python
"""clean_transcript.py - Очистка транскриптов от мета-мусора"""
import re
from typing import str

def clean_transcript(raw_text: str) -> dict:
    """
    Очистка транскрипта от:
    - Приветствий и прощаний
    - Рекламных интеграций
    - Междометий и повторов
    - HTML-тегов
    """
    text = raw_text
    
    # Удаление HTML-тегов
    text = re.sub(r'<[^>]+>', '', text)
    
    # Удаление приветствий/прощаний
    greetings = [
        r'приветствую.*?мир',
        r'добро пожаловать',
        r'с вами был.*?канал',
        r'подписывайтесь.*?лайк',
        r'ссылка будет в описании',
        r'ставьте лайк',
        r'комментарий.*?подписка'
    ]
    for pattern in greetings:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)
    
    # Удаление рекламных интеграций
    ad_patterns = [
        r'оплатить.*?подписку',
        r'иностранны.*?карта',
        r'зарубот',
        r'ссылка.*?описании.*?телеграм',
        r'telegram.*?канал.*?ссылка'
    ]
    for pattern in ad_patterns:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)
    
    # Удаление междометий
    filler_words = [
        r'\bну\b', r'\bкороче\b', r'\bвот\b', r'\bээ\b',
        r'\bмм\b', r'\bто есть\b', r'\bполучается\b'
    ]
    for pattern in filler_words:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)
    
    # Удаление повторов
    text = re.sub(r'(\b\w+\b)\s+\1+', r'\1', text)
    
    # Удаление лишних пробелов
    text = re.sub(r'\s+', ' ', text).strip()
    
    # Подсчет метрик
    original_length = len(raw_text)
    cleaned_length = len(text)
    
    return {
        "clean_text": text,
        "original_length": original_length,
        "cleaned_length": cleaned_length,
        "reduction_percent": round((1 - cleaned_length / original_length) * 100, 2)
    }
```

### Скрипт анонимизации
```python
"""anonymize.py - Анонимизация PII перед отправкой в API"""
import re
from typing import str

def anonymize_pii(text: str) -> str:
    """
    Замена PII на плейсхолдеры:
    - Email → [EMAIL]
    - Телефон → [PHONE]
    - Имя → [NAME]
    - Сумма → [AMOUNT]
    """
    # Email
    text = re.sub(r'[\w.-]+@[\w.-]+\.\w+', '[EMAIL]', text)
    
    # Телефон (международный формат)
    text = re.sub(r'\+?\d{10,13}', '[PHONE]', text)
    
    # Имена (заглавные слова в начале предложения)
    text = re.sub(r'(?:^|\.\s+)([А-ЯЁ][а-яё]+)', '[NAME]', text)
    
    # Суммы
    text = re.sub(r'\b\d+[\s]?(?:руб|₽|доллар|USD|RUB)\b', '[AMOUNT]', text)
    
    return text
```

### API-клиент Google AI Studio
```python
"""gemini_client.py - Клиент для Google AI Studio API"""
import httpx
from typing import Optional

class GeminiClient:
    def __init__(self, api_key: str, model: str = "gemini-1.5-pro"):
        self.api_key = api_key
        self.model = model
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        self.client = httpx.Client(timeout=60)
    
    def generate(self, prompt: str, max_tokens: int = 4096) -> Optional[str]:
        """Генерация контента через Gemini API."""
        url = f"{self.base_url}/models/{self.model}:generateContent"
        
        payload = {
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": 0.7
            }
        }
        
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json"
        }
        
        try:
            response = self.client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print(f"Gemini API error: {e}")
            return None
    
    def classify(self, text: str) -> Optional[dict]:
        """Классификация контента."""
        prompt = f"""Classify this content into JSON format:
{{
  "category": "technical|workflow|reference|prompt",
  "topics": ["topic1", "topic2"],
  "quality_score": 0.0-1.0,
  "summary": "brief summary"
}}

Content: {text}"""
        
        result = self.generate(prompt)
        if result:
            try:
                import json
                return json.loads(result)
            except:
                return None
        return None
```

---

## 5. Docker Compose конфигурация

```yaml
version: '3.8'

services:
  n8n:
    image: n8nio/n8n:latest
    ports:
      - "5678:5678"
    environment:
      - N8N_BASIC_AUTH_ACTIVE=true
      - N8N_BASIC_AUTH_USER=${N8N_USER}
      - N8N_BASIC_AUTH_PASSWORD=${N8N_PASSWORD}
      - N8N_HOST=${DOMAIN}
      - N8N_PROTOCOL=https
      - WEBHOOK_URL=https://${DOMAIN}/
      - DB_TYPE=postgresdb
      - DB_POSTGRESDB_HOST=postgres
      - DB_POSTGRESDB_PORT=5432
      - DB_POSTGRESDB_DATABASE=n8n
      - DB_POSTGRESDB_USER=${POSTGRES_USER}
      - DB_POSTGRESDB_PASSWORD=${POSTGRES_PASSWORD}
    volumes:
      - n8n_data:/home/node/.n8n
    depends_on:
      - postgres
      - redis
    restart: unless-stopped

  postgres:
    image: postgres:16-alpine
    environment:
      - POSTGRES_DB=n8n
      - POSTGRES_USER=${POSTGRES_USER}
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/data
    restart: unless-stopped

  content-api:
    build: ./content-api
    ports:
      - "8000:8000"
    environment:
      - GEMINI_API_KEY=${GEMINI_API_KEY}
      - DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/n8n
    depends_on:
      - postgres
    restart: unless-stopped

volumes:
  n8n_data:
  postgres_data:
  redis_data:
```

---

## 6. Безопасность

### Анонимизация перед AI API
```python
# Все данные проходят через anonymize_pii() перед отправкой в Gemini
# Исключение: публичные данные (статьи, документация)
```

### Хранение API ключей
```bash
# .env файл (никогда в коде)
GEMINI_API_KEY=your_key_here
POSTGRES_USER=n8n_user
POSTGRES_PASSWORD=secure_password_here
N8N_USER=admin
N8N_PASSWORD=secure_password_here
```

### Rate Limiting
```python
# В n8n: HTTP Request node с retry logic
{
  "retry": {
    "maxRetries": 3,
    "retryInterval": 1000,
    "retryOn": [429, 500, 502, 503, 504]
  }
}
```

### Error Handling
```python
# Обработка ошибок API
error_codes = {
    429: "Rate limit exceeded - retry after delay",
    400: "Invalid request - check payload",
    401: "Unauthorized - check API key",
    500: "Server error - retry",
    503: "Service unavailable - retry"
}
```

---

## 7. Мониторинг

### Логирование
- Все workflow логируются в `workflow_logs`
- API использование трекается в `api_usage`
- Ошибки алертятся в Telegram

### Метрики
- Количество обработанных источников
- Средний quality_score
- Стоимость API (USD)
- Время обработки (ms)

### Алерты
- Rate limit exceeded
- API key expired
- High error rate (>5%)
- Low quality score (<0.5)
