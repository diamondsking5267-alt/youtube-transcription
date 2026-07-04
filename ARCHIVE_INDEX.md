# ARCHIVE_INDEX: Системный реестр исходников

## Классификация по инженерной ценности

### Категория A: Критически важно (использовать в курсе)

| # | Файл | Технические теги | Инженерные паттерны |
|---|------|------------------|---------------------|
| 1 | Obsidian + Claude Code | `#obsidian`, `#git`, `#knowledge-base`, `#semantic-search` | Persistent Knowledge Base, Git Sync, Auto-indexing |
| 2 | Karpathy + Claude | `#wiki`, `#context`, `#memory`, `#indexing` | Wiki-System, Context Chains, Persistent Memory |
| 3 | Контент-завод Claude | `#automation`, `#prompts`, `#filters`, `#projects` | Content Pipeline, Project Context, 27 Filters |
| 4 | Авто-блог Дзен ч1 | `#parsing`, `#cron`, `#api`, `#automation` | Auto-posting, Scheduled Publishing, API Integration |
| 5 | Авто-постинг Дзен ч2 | `#n8n`, `#make`, `#workflow`, `#google-sheets` | Visual Automation, Webhook-based, Data Pipeline |

### Категория B: Полезно (дополнительные материалы)

| # | Файл | Технические теги | Инженерные паттерны |
|---|------|------------------|---------------------|
| 6 | 10 Claude Skills | `#skills`, `#mcp`, `#tools`, `#installation` | Skill-based Architecture, MCP Tools, Plugin System |
| 7 | ИИ-команда | `#prompts`, `#knowledge-base`, `#monetization` | Prompt Engineering, Knowledge Loading, API Design |
| 8 | Claude Design | `#design-system`, `#mcp`, `#css`, `#tokens` | Design Tokens, MCP Integration, Auto-generation |

### Категория C: Низкий приоритет (игнорировать)

| # | Файл | Причина |
|---|------|---------|
| 9 | NotebookLM | Google-продукт, не локально |
| 10 | Rick Astley | Тестовый файл |

---

## Извлеченные технические стеки

### Стек 1: Obsidian + Claude Code
```
Компоненты:
- Obsidian (Markdown + YAML frontmatter)
- Git (синхронизация)
- Claude Code (AI-ассистент)
- MCP-инструменты (расширения)

Паттерн:
Документы → Obsidian Vault → Git → Claude Code → Semantic Search → Answer
```

### Стек 2: n8n + Gemini API
```
Компоненты:
- n8n (оркестрация)
- PostgreSQL (данные)
- Gemini API (AI)
- Telegram Bot (уведомления)

Паттерн:
Cron/Webhook → n8n → HTTP Request (Gemini) → Switch → Action → Store
```

### Стек 3: Python API + PostgreSQL
```
Компоненты:
- FastAPI (API)
- PostgreSQL (данные)
- httpx (HTTP клиент)
- Gemini API (AI)

Паттерн:
Request → Clean → Classify → Process → Store → Respond
```

---

## Конкретные команды и конфиги

### Установка 3X-UI (VPN сервер)
```bash
bash <(curl -Ls https://raw.githubusercontent.com/mhsanaei/3x-ui/master/install.sh)
```

### Установка sing-box (VPN клиент)
```bash
# Windows
winget install sing-box.sing-box

# macOS
brew install sing-box

# Linux
curl -fsSL https://sing-box.app/deb-install.sh | sudo bash
```

### Установка n8n
```bash
# Docker
docker run -it --rm \
  --name n8n \
  -p 5678:5678 \
  -v n8n_data:/home/node/.n8n \
  n8nio/n8n

# Docker Compose
docker compose up -d
```

### Установка Obsidian
```bash
# Windows
winget install Obsidian.Obsidian

# macOS
brew install --cask obsidian

# Linux
# Скачать с obsidian.md
```

### Получение API ключа Google AI Studio
```
1. Перейти на aistudio.google.com
2. Войти в Google аккаунт
3. API Keys → Create API Key
4. Скопировать ключ
5. ВАЖНО: Settings → Data → Don't save
```

---

## Форматы данных для n8n

### Google Sheets (планировщик)
```json
{
  "spreadsheet_id": "YOUR_SPREADSHEET_ID",
  "sheet_name": "Topics",
  "columns": {
    "A": "topic",
    "B": "status",
    "C": "scheduled_date"
  }
}
```

### PostgreSQL (хранилище)
```sql
-- Таблица для контента
CREATE TABLE content_pool (
    id SERIAL PRIMARY KEY,
    title VARCHAR(500),
    content TEXT,
    classification JSONB,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Telegram Bot (уведомления)
```json
{
  "chat_id": "YOUR_CHAT_ID",
  "text": "New content: {{ $json.title }}",
  "parse_mode": "Markdown"
}
```

---

## Связи с текущим стеком проекта

### Интеграция
- `avito-automation` → n8n (workflow для парсинга вакансий)
- `bot tg` → Telegram Bot API (уведомления)
- `content-factory-2.0` → Gemini API (генерация контента)
- `youtube-transcription` → Groq Whisper (транскрибация)
- `knowledge-factory` → Obsidian (база знаний)

### Точки расширения
- Добавить VPN интеграцию в n8n workflow
- Подключить MiMo Code как альтернативу Claude
- Настроить автоматическую ротацию API ключей
- Добавить Prometheus + Grafana для мониторинга
