# YouTube Transcription

> Транскрипция YouTube видео (субтитры → Whisper fallback)

## Назначение
Скачивает субтитры (ручные или авто) через yt-dlp, при отсутствии — скачивает аудио и транскрибирует через Groq Whisper API (whisper-large-v3). Обрабатывает прокси Windows (SOCKS5) для пользователей с блокировкой Groq.

## Стек технологий
- **Язык:** Python 3.11
- **Библиотеки:** yt-dlp, Groq Python SDK, httpx
- **API:** Groq Whisper (whisper-large-v3)

## Быстрый старт
```bash
# Клонирование
git clone <url>

# Настройка
cp .env.example .env
# Заполнить GROQ_API_KEY

# Транскрипция
python transcribe.py "https://youtube.com/watch?v=..."
```

## Структура
```
youtube-transcription/
├── transcribe.py          # Основной скрипт (322 строки)
├── validate_transcripts.py # Валидация транскрипций
├── output/                # Транскрипции (вывод)
├── docker-compose.yml     # Docker деплой
├── deploy.sh              # Скрипт деплоя
└── README.md
```

## Деплой
Docker Compose. Windows-only: использует winreg для определения прокси.

## Контакты / Ответственный
@kryak
