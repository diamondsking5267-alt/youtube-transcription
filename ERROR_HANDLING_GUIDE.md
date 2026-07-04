# ERROR_HANDLING_GUIDE.md: Регламент живучести системы

## 1. Telegram Bot API ошибки

### 1.1 Ошибка 429 (Too Many Requests)

**Причина**: Превышен лимит запросов к Telegram Bot API (30 сообщений/мин в один чат).

**Решение в n8n**:

#### Настройка Retry Policy в ноде HTTP Request:

```json
{
  "type": "n8n-nodes-base.httpRequest",
  "parameters": {
    "method": "POST",
    "url": "=https://api.telegram.org/bot{{ $env.TELEGRAM_BOT_TOKEN }}/sendMessage",
    "sendBody": true,
    "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify({...}) }}",
    "options": {
      "timeout": 30000,
      "retry": {
        "enabled": true,
        "maxRetries": 5,
        "retryInterval": 5000,
        "retryOn": [429, 500, 502, 503, 504],
        "exponentialBackoff": true
      }
    }
  }
}
```

#### Автоматическая обработка Retry-After:

Создайте вспомогательную ноду Code для извлечения времени ожидания:

```javascript
// Code Node: Parse Retry-After header
const response = $input.first().json;
const retryAfter = response.headers?.['retry-after'] || 60;

// Store retry information
return [{
  json: {
    retry_after: parseInt(retryAfter),
    should_retry: true,
    message: `Rate limited. Retrying after ${retryAfter} seconds.`
  }
}];
```

#### Настройка Error Trigger Workflow:

1. Создайте новый workflow
2. Добавьте ноду **Error Trigger**
3. Подключите обработчик:

```json
{
  "nodes": [
    {
      "parameters": {
        "rule": {
          "interval": [{
            "field": "errorWorkflow"
          }]
        }
      },
      "type": "n8n-nodes-base.errorTrigger",
      "name": "Error Trigger"
    },
    {
      "parameters": {
        "jsCode": "// Parse error details\nconst error = $input.first().json;\n\nconst isRetryable = [429, 500, 502, 503, 504].includes(error.httpCode);\nconst retryAfter = error.headers?.['retry-after'] || 60;\n\nreturn [{\n  json: {\n    ...error,\n    is_retryable: isRetryable,\n    retry_after: parseInt(retryAfter),\n    should_alert: error.httpCode === 429\n  }\n}];"
      },
      "type": "n8n-nodes-base.code",
      "name": "Parse Error"
    },
    {
      "parameters": {
        "conditions": {
          "boolean": [{
            "value1": "={{ $json.is_retryable }}",
            "value2": true
          }]
        }
      },
      "type": "n8n-nodes-base.if",
      "name": "Is Retryable?"
    },
    {
      "parameters": {
        "method": "POST",
        "url": "=https://api.telegram.org/bot{{ $env.TELEGRAM_BOT_TOKEN }}/sendMessage",
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ JSON.stringify({ chat_id: $env.TELEGRAM_REVIEW_CHAT_ID, text: '⚠️ *API Rate Limit*\\n\\nService: ' + $json.workflow.name + '\\nError: ' + $json.httpCode + '\\nRetry after: ' + $json.retry_after + 's', parse_mode: 'Markdown' }) }}"
      },
      "type": "n8n-nodes-base.httpRequest",
      "name": "Send Alert"
    },
    {
      "parameters": {
        "amount": "={{ $json.retry_after }}",
        "unit": "seconds"
      },
      "type": "n8n-nodes-base.wait",
      "name": "Wait for Retry"
    }
  ]
}
```

### 1.2 Ошибка 400 (Bad Request)

**Причина**: Некорректная Markdown-разметка в сообщении.

**Решение**: Валидация и очистка Markdown перед отправкой.

#### Code Node для очистки Markdown:

```javascript
// Code Node: Clean Telegram Markdown
const text = $input.first().json.text;

function cleanTelegramMarkdown(text) {
  // Escape special characters that break MarkdownV2
  let cleaned = text
    .replace(/([_*\[\]()~`>#+\-=|{}.!\\])/g, '\\$1')
    .replace(/\n/g, '\\n')
    .replace(/\t/g, '  ');
  
  // Fix common issues
  cleaned = cleaned
    .replace(/\\n\\n/g, '\\n\\n')  // Preserve double line breaks
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '[$1]\\($2\\)')  // Fix links
  
  return cleaned;
}

const cleanedText = cleanTelegramMarkdown(text);

return [{
  json: {
    ...$input.first().json,
    text: cleanedText,
    parse_mode: 'MarkdownV2'
  }
}];
```

#### Альтернатива: Использование HTML вместо Markdown:

```json
{
  "method": "POST",
  "url": "=https://api.telegram.org/bot{{ $env.TELEGRAM_BOT_TOKEN }}/sendMessage",
  "sendBody": true,
  "specifyBody": "json",
  "jsonBody": "={{ JSON.stringify({ chat_id: $json.chat_id, text: '<b>' + $json.title + '</b>\\n\\n' + $json.content, parse_mode: 'HTML', disable_web_page_preview: true }) }}"
}
```

#### Code Node для конвертации Markdown в HTML:

```javascript
// Code Node: Convert Markdown to Telegram HTML
const text = $input.first().json.text;

function markdownToTelegramHtml(text) {
  let html = text
    // Bold
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/\*([^*]+)\*/g, '<i>$1</i>')
    // Code blocks
    .replace(/```(\w+)?\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    // Links
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>')
    // Line breaks
    .replace(/\n/g, '\n');
  
  return html;
}

const htmlText = markdownToTelegramHtml(text);

return [{
  json: {
    ...$input.first().json,
    text: htmlText,
    parse_mode: 'HTML'
  }
}];
```

---

## 2. Google AI Studio API ошибки

### 2.1 Таймаут прокси/соединения

**Причина**: Превышено время ожидания ответа от Gemini API (обычно 60 секунд).

**Решение**: Увеличение таймаута + retry с exponential backoff.

#### Настройка в ноде HTTP Request:

```json
{
  "parameters": {
    "method": "POST",
    "url": "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent",
    "sendHeaders": true,
    "headerParameters": {
      "parameters": [{
        "name": "x-goog-api-key",
        "value": "={{ $env.GEMINI_API_KEY }}"
      }]
    },
    "sendBody": true,
    "specifyBody": "json",
    "jsonBody": "={{ JSON.stringify({ contents: [{ parts: [{ text: $json.prompt }] }], generationConfig: { maxOutputTokens: 4096 } }) }}",
    "options": {
      "timeout": 120000,
      "retry": {
        "enabled": true,
        "maxRetries": 5,
        "retryInterval": 2000,
        "retryOn": [408, 429, 500, 502, 503, 504],
        "exponentialBackoff": true
      }
    }
  }
}
```

#### Python retry decorator (для Content API):

```python
import time
from functools import wraps
from typing import Callable, Any

def retry_with_backoff(
    max_retries: int = 5,
    initial_delay: float = 2.0,
    exponential_base: float = 2.0,
    max_delay: float = 60.0,
    retryable_exceptions: tuple = (Exception,)
):
    """Decorator for retry with exponential backoff."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            delay = initial_delay
            last_exception = None
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as e:
                    last_exception = e
                    
                    if attempt == max_retries:
                        break
                    
                    # Check for rate limit header
                    if hasattr(e, 'response') and hasattr(e.response, 'headers'):
                        retry_after = e.response.headers.get('retry-after')
                        if retry_after:
                            delay = min(float(retry_after), max_delay)
                    
                    time.sleep(delay)
                    delay = min(delay * exponential_base, max_delay)
            
            raise last_exception
        return wrapper
    return decorator

# Usage
@retry_with_backoff(max_retries=3, initial_delay=5.0)
def call_gemini_api(prompt: str) -> str:
    # API call logic here
    pass
```

### 2.2 Rate Limit (429)

**Причина**: Превышен лимит запросов (1000/day, 15 RPM).

**Решение**: Очередь запросов + throttle.

#### n8n Queue Pattern:

```javascript
// Code Node: Rate Limiter
const now = Date.now();
const windowMs = 60000; // 1 minute
const maxRequests = 15;

// Get or initialize rate limit state
const state = $getWorkflowStaticData('global');
if (!state.apiCalls) {
  state.apiCalls = [];
}

// Remove old entries
state.apiCalls = state.apiCalls.filter(timestamp => now - timestamp < windowMs);

// Check if we can proceed
if (state.apiCalls.length >= maxRequests) {
  const waitTime = windowMs - (now - state.apiCalls[0]);
  return [{
    json: {
      wait: true,
      wait_ms: waitTime,
      message: `Rate limit reached. Wait ${Math.ceil(waitTime/1000)}s`
    }
  }];
}

// Record this call
state.apiCalls.push(now);

return [{
  json: {
    wait: false,
    remaining: maxRequests - state.apiCalls.length
  }
}];
```

---

## 3. PostgreSQL ошибки

### 3.1 Connection Refused

**Причина**: PostgreSQL не запущен или недоступен.

**Решение**: Проверка здоровья + автоперезапуск.

#### Healthcheck в docker-compose.yml:

```yaml
postgres:
  image: postgres:16-alpine
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
    interval: 10s
    timeout: 5s
    retries: 5
    start_period: 30s
```

#### n8n retry для PostgreSQL:

```json
{
  "parameters": {
    "operation": "executeQuery",
    "query": "SELECT 1",
    "options": {
      "queryTimeout": 5000,
      "connectTimeout": 10000
    }
  },
  "type": "n8n-nodes-base.postgres",
  "retryOnFail": true,
  "maxTries": 3,
  "waitBetweenTries": 2000
}
```

### 3.2 Lock Timeout

**Причина**: Долгая блокировка таблицы.

**Решение**: Оптимизация запросов + таймауты.

```sql
-- Установка таймаута на сессию
SET lock_timeout = '5s';

-- Использование NOWAIT для немедленного отклика
SELECT * FROM processed_content WHERE id = 1 FOR UPDATE NOWAIT;

-- Использование SKIP LOCKED для очередей
SELECT * FROM schedule 
WHERE status = 'scheduled' AND scheduled_at <= NOW()
ORDER BY scheduled_at 
LIMIT 1 
FOR UPDATE SKIP LOCKED;
```

---

## 4. Redis ошибки

### 4.1 Connection Refused

**Причина**: Redis не запущен.

**Решение**: Fallback на in-memory кэш.

```javascript
// Code Node: Redis with fallback
let cache;

try {
  // Try Redis first
  const redis = require('redis');
  cache = redis.createClient({
    url: `redis://redis:6379`
  });
  await cache.connect();
} catch (error) {
  // Fallback to in-memory
  const NodeCache = require('node-cache');
  cache = new NodeCache({ stdTTL: 300 });
}

// Usage
async function getCached(key) {
  try {
    return await cache.get(key);
  } catch {
    return null;
  }
}

async function setCached(key, value, ttl = 300) {
  try {
    await cache.set(key, value, { EX: ttl });
  } catch {
    // Ignore cache errors
  }
}
```

---

## 5. Общая стратегия ошибок

### 5.1 Error Workflow в n8n

Создайте глобальный error workflow:

```json
{
  "name": "Global Error Handler",
  "nodes": [
    {
      "parameters": {},
      "type": "n8n-nodes-base.errorTrigger",
      "name": "Error Trigger"
    },
    {
      "parameters": {
        "jsCode": "// Classify error\nconst error = $input.first().json;\n\nconst errorClassification = {\n  '429': { severity: 'warning', action: 'retry' },\n  '400': { severity: 'error', action: 'fix_payload' },\n  '401': { severity: 'critical', action: 'check_credentials' },\n  '403': { severity: 'critical', action: 'check_permissions' },\n  '500': { severity: 'error', action: 'retry' },\n  '502': { severity: 'error', action: 'retry' },\n  '503': { severity: 'warning', action: 'retry_later' }\n};\n\nconst classification = errorClassification[error.httpCode] || \n  { severity: 'unknown', action: 'log' };\n\nreturn [{\n  json: {\n    ...error,\n    classification\n  }\n}];"
      },
      "type": "n8n-nodes-base.code",
      "name": "Classify Error"
    },
    {
      "parameters": {
        "method": "POST",
        "url": "=https://api.telegram.org/bot{{ $env.TELEGRAM_BOT_TOKEN }}/sendMessage",
        "sendBody": true,
        "specifyBody": "json",
        "jsonBody": "={{ JSON.stringify({ chat_id: $env.TELEGRAM_REVIEW_CHAT_ID, text: '🚨 *Error Alert*\\n\\n*Workflow:* ' + $json.workflow.name + '\\n*Error:* ' + $json.httpCode + ' - ' + $json.message + '\\n*Severity:* ' + $json.classification.severity + '\\n*Action:* ' + $json.classification.action, parse_mode: 'Markdown' }) }}"
      },
      "type": "n8n-nodes-base.httpRequest",
      "name": "Send Alert to Telegram"
    }
  ]
}
```

### 5.2 Мониторинг через Prometheus + Grafana

```yaml
# docker-compose.yml addition
prometheus:
  image: prom/prometheus:latest
  volumes:
    - ./prometheus.yml:/etc/prometheus/prometheus.yml
  ports:
    - "9090:9090"

grafana:
  image: grafana/grafana:latest
  ports:
    - "3000:3000"
  environment:
    - GF_SECURITY_ADMIN_PASSWORD=admin
```

### 5.3 Логирование ошибок

```javascript
// Code Node: Structured Error Logging
const error = $input.first().json;

const logEntry = {
  timestamp: new Date().toISOString(),
  level: 'error',
  workflow_id: $workflow.id,
  workflow_name: $workflow.name,
  execution_id: $execution.id,
  node_name: error.node?.name || 'unknown',
  error_code: error.httpCode || 'UNKNOWN',
  error_message: error.message,
  error_stack: error.stack,
  input_data: error.data?.input,
  context: error.context
};

// Send to logging service
console.error(JSON.stringify(logEntry));

// Store in database
return [{
  json: logEntry
}];
```

---

## 6. Чек-лист при деплое

### Перед запуском
- [ ] .env файл заполнен (все токены вставлены)
- [ ] Права на .env: `chmod 600 .env`
- [ ] Docker и Docker Compose установлены
- [ ] Порты 5678, 5433, 6379, 8000 свободны
- [ ] Firewall настроен (ufw allow 5678, 5433)
- [ ] SSL сертификат (для production)

### После запуска
- [ ] Все контейнеры в состоянии "healthy"
- [ ] n8n доступен по HTTP
- [ ] PostgreSQL отвечает на запросы
- [ ] Redis отвечает на PING
- [ ] Content API отвечает на /health
- [ ] Workflow импортирован в n8n
- [ ] Credentials настроены в n8n
- [ ] Тестовый workflow выполнен успешно

### Мониторинг
- [ ] Логи контейнеров не содержат ошибок
- [ ] API ключи работают
- [ ] Telegram бот отвечает
- [ ] Ошибки алертся в Telegram

---

## 7. Команды для отладки

```bash
# Просмотр логов всех контейнеров
docker compose logs -f

# Просмотр логов конкретного сервиса
docker compose logs -f n8n
docker compose logs -f postgres

# Проверка состояния контейнеров
docker compose ps

# Проверка здоровья PostgreSQL
docker compose exec postgres pg_isready -U content_user -d content_factory

# Проверка Redis
docker compose exec redis redis-cli ping

# Перезапуск конкретного сервиса
docker compose restart n8n

# Полная пересборка
docker compose down
docker compose build --no-cache
docker compose up -d

# Проверка портов
netstat -tlnp | grep -E '5678|5433|6379|8000'
```
