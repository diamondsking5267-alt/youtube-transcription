# COURSE_PLAN: 3-дневный курс "Инженерная автоматизация ИИ"

## День 1: Инфраструктура и безопасность

### Блок 1.1: Архитектура доступа (2 часа)

#### Слайды
1. **Проблема**: Блокировки API из РФ
2. **Решение**: VPN (VLESS/3X-UI/sing-box)
3. **Архитектура**:
```
Клиент → sing-box → VLESS → 3X-UI (VPS) → Internet
```
4. **Настройка сервера**:
```bash
# Установка 3X-UI
bash <(curl -Ls https://raw.githubusercontent.com/mhsanaei/3x-ui/master/install.sh)

# Настройка VLESS + WebSocket + TLS
# Через WebUI: http://YOUR_IP:5678
```
5. **Настройка клиента (sing-box)**:
```json
{
  "outbounds": [{
    "type": "vless",
    "server": "YOUR_SERVER_IP",
    "server_port": 443,
    "uuid": "YOUR_UUID",
    "flow": "xtls-rprx-vision",
    "tls": {"enabled": true, "server_name": "YOUR_DOMAIN"}
  }]
}
```
6. **Прокси для API**: Proxifier → SOCKS5 (KZ/US)
7. **eSIM**: Резервный канал

#### Демо
- Установка 3X-UI на Ubuntu VPS
- Настройка sing-box клиента
- Тестирование соединения

#### Практика
- Установить sing-box
- Подключиться к VPN
- Проверить доступ к Google/GitHub

---

### Блок 1.2: Google AI Studio API (2 часа)

#### Слайды
1. **Что такое Google AI Studio**: Бесплатный доступ к Gemini API
2. **Критически важно**: Отключить обучение на данных
   - Google AI Studio → Settings → Data → "Don't save"
3. **Получение API ключа**:
   - Google AI Studio → API Keys → Create
   - Хранение: `.env` (никогда в коде)
4. **Модели**:
   - Gemini 1.5 Pro: 1M context, best quality
   - Gemini 1.5 Flash: faster, cheaper
5. **Лимиты**: 1000 requests/day, 15 RPM
6. **Анонимизация PII**: Перед отправкой в API

#### Код
```python
# .env
GEMINI_API_KEY=AIzaSy...

# gemini_client.py
import httpx

class GeminiClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
    
    def generate(self, prompt: str) -> str:
        url = f"{self.base_url}/models/gemini-1.5-pro:generateContent"
        headers = {"x-goog-api-key": self.api_key}
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        response = httpx.post(url, json=payload, headers=headers)
        return response.json()["candidates"][0]["content"]["parts"][0]["text"]
```

#### Демо
- Получение API ключа
- Отправка тестового запроса
- Обработка ошибок (429, 401)

#### Практика
- Получить API ключ
- Отправить 3 запроса к Gemini
- Обработать ошибку rate limit

---

### Блок 1.3: Obsidian + Git (2 часа)

#### Слайды
1. **Зачем**: Бесплатная синхронизация знаний
2. **Архитектура**:
```
Obsidian Vault → Git → GitHub → Синхронизация
```
3. **Установка**:
```bash
# Git
# Скачать с github.com

# Obsidian
# Скачать с obsidian.md
```
4. **Настройка**:
   - Создать vault
   - Инициализировать Git
   - Подключить GitHub
5. **Формат заметок (Karpathy)**:
```yaml
---
type: technical_guide
tags: [n8n, api]
date: 2026-06-15
---

# Название
## Описание
## Код/Конфиг
## Источники
```

#### Демо
- Установка Obsidian + Git
- Создание vault со структурой
- Первый коммит в GitHub

#### Практика
- Установить Obsidian
- Создать vault
- Настроить Git синхронизацию

---

## День 2: Автоматизация и оркестрация

### Блок 2.1: n8n — визуальная автоматизация (3 часа)

#### Слайды
1. **Что такое n8n**: Open-source автоматизация (аналог Make/Zapier)
2. **Деплой**:
```yaml
# docker-compose.yml
version: '3.8'
services:
  n8n:
    image: n8nio/n8n:latest
    ports:
      - "5678:5678"
    environment:
      - DB_TYPE=postgresdb
      - DB_POSTGRESDB_HOST=postgres
      - DB_POSTGRESDB_DATABASE=n8n
    volumes:
      - n8n_data:/home/node/.n8n
  postgres:
    image: postgres:16-alpine
    environment:
      - POSTGRES_DB=n8n
```
3. **Типовые ноды**:
   - Cron Trigger
   - HTTP Request
   - PostgreSQL/Google Sheets
   - Switch (маршрутизация)
   - Wait (human-in-the-loop)
4. **Интеграция с AI**:
   - HTTP Request → Gemini API
   - JSON обработка
   - Retry logic

#### Конкретный workflow: Классификация заявок
```
Webhook (входящая заявка)
  → HTTP Request (Gemini: classify)
    → Switch (по category)
      → technical → Technical Channel
      → workflow → Workflow Channel
      → reference → Reference Channel
    → PostgreSQL (store)
    → Telegram (notification)
```

#### Демо
- Установка n8n через Docker
- Создание первого workflow
- Интеграция с Gemini API

#### Практика
- Развернуть n8n
- Создать workflow "Классификация заявок"
- Протестировать на реальных данных

---

### Блок 2.2: Python API для контент-завода (3 часа)

#### Слайды
1. **Архитектура**:
```
n8n → HTTP Request → Python API → Gemini → PostgreSQL
```
2. **Эндпоинты**:
   - POST /api/clean — очистка транскриптов
   - POST /api/classify — классификация
   - POST /api/generate — генерация контента
3. **Ошибки**: Retry, rate limiting, fallback

#### Код
```python
# main.py
from fastapi import FastAPI
import httpx

app = FastAPI()

@app.post("/api/clean")
async def clean(text: str):
    # Очистка от мета-мусора
    cleaned = clean_transcript(text)
    return {"clean_text": cleaned}

@app.post("/api/classify")
async def classify(text: str):
    # Классификация через Gemini
    client = GeminiClient(api_key=GEMINI_API_KEY)
    result = client.generate(f"Classify: {text}")
    return json.loads(result)
```

#### Демо
- Запуск Python API
- Тестирование эндпоинтов
- Интеграция с n8n

#### Практика
- Написать /api/clean
- Написать /api/classify
- Подключить к n8n

---

## День 3: Практика и MVP

### Блок 3.1: MVP 1 — Безопасный ассистент по документам (3 часа)

#### Архитектура
```
Документы (Markdown) → Obsidian Vault
  → Claude Code (индексация)
    → Семантический поиск
      → Ответ с ссылками
```

#### Шаги
1. Создать Obsidian vault
2. Загрузить документы
3. Настроить Claude Code
4. Протестировать поиск

#### Демо
- Поиск по базе знаний
- Ссылки на источники
- Анонимизация PII

---

### Блок 3.2: MVP 2 — Парсер встреч (3 часа)

#### Архитектура
```
Запись встречи → Groq Whisper → Claude → Obsidian → Telegram
```

#### Шаги
1. Настроить запись
2. Транскрибация через Groq
3. Суммаризация через Claude
4. Запись в Obsidian

#### Демо
- Транскрибация видео
- Создание саммити
- Уведомление в Telegram

---

### Блок 3.3: MVP 3 — n8n-классификатор (4 часа)

#### Архитектура
```
Webhook → Gemini (classify) → Switch → Telegram/BД
```

#### Шаги
1. Развернуть n8n
2. Создать workflow
3. Интегрировать Gemini
4. Настроить маршрутизацию

#### Демо
- Полный pipeline
- Классификация на лету
- Уведомления

---

### Блок 3.4: MVP 4 — Автогенератор документов (2 часа)

#### Архитектура
```
Заметки → Claude → Markdown → Obsidian → Google Drive
```

#### Шаги
1. Собрать заметки
2. Структурировать через AI
3. Сгенерировать документ
4. Сохранить

#### Демо
- Генерация ТЗ
- Форматирование
- Экспорт

---

## Материалы для преподавателя

### Необходимые инструменты
1. VPS (Ubuntu 24.04, 2+ vCPU, 4+ GB RAM)
2. Доменное имя (для TLS)
3. API ключи: Google AI Studio, Groq, Telegram Bot
4. VPN-сервер (3X-UI/sing-box)
5. Proxifier (для прокси)

### Демо-сценарии
1. **Демо 1**: Установка 3X-UI + sing-box (30 мин)
2. **Демо 2**: Настройка n8n + Gemini (45 мин)
3. **Демо 3**: Python API + интеграция (30 мин)
4. **Демо 4**: MVP запуск (30 мин)

### Домашние задания
1. **День 1**: Настроить VPN + получить API ключи
2. **День 2**: Развернуть n8n + создать workflow
3. **День 3**: Собрать MVP + задеплоить

### Структура слайдов
- День 1: 40 слайдов (инфраструктура + безопасность)
- День 2: 35 слайдов (автоматизация + API)
- День 3: 25 слайдов (практика + MVP)
- Итого: 100 слайдов + 15 практических блоков
