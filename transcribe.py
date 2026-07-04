import os
import sys
import re
import time
import tempfile
import urllib.request
import json
import winreg
import socket
from dotenv import load_dotenv
import yt_dlp

# Загружаем переменные окружения
load_dotenv()

# Получаем API ключ Groq
groq_api_key = os.getenv("GROQ_API_KEY")

# ============================================================
# Прокси и сеть
# ============================================================

def get_registry_proxy():
    """Считывает системные настройки прокси (SOCKS5/HTTP) из реестра Windows."""
    try:
        reg_key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        )
        proxy_server, _ = winreg.QueryValueEx(reg_key, "ProxyServer")
        winreg.CloseKey(reg_key)

        if proxy_server:
            proxy_server = proxy_server.strip()
            if "socks=" in proxy_server:
                return f"socks5://{proxy_server.replace('socks=', '').strip()}"
            elif "http=" in proxy_server:
                parts = proxy_server.split(";")
                for part in parts:
                    if part.startswith("https="):
                        return f"http://{part.replace('https=', '').strip()}"
                    if part.startswith("http="):
                        return f"http://{part.replace('http=', '').strip()}"
            elif ";" not in proxy_server and ":" in proxy_server:
                return f"http://{proxy_server}"
    except Exception:
        pass
    return None

def is_proxy_alive(proxy_url):
    """Проверяет, доступен (открыт) ли порт прокси-сервера."""
    if not proxy_url:
        return False
    try:
        host_port = proxy_url.split("//")[-1]
        host, port = host_port.split(":")
        port = int(port)
        s = socket.socket()
        s.settimeout(0.5)
        s.connect((host, port))
        s.close()
        return True
    except Exception:
        return False

# ============================================================
# Метод 1: youtube-transcript-api (самый быстрый)
# ============================================================

def try_transcript_api(video_id, proxy_url=None):
    """Пробует получить субтитры через youtube-transcript-api."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        from youtube_transcript_api.proxies import GenericProxyConfig
    except ImportError:
        print("  youtube-transcript-api не установлен, пропускаю.")
        return None

    try:
        kwargs = {}
        if proxy_url and is_proxy_alive(proxy_url):
            # Преобразуем socks5:// в формат для GenericProxyConfig
            if proxy_url.startswith("socks5://"):
                kwargs["proxy_config"] = GenericProxyConfig(
                    https_url=proxy_url,
                    http_url=proxy_url,
                )
            elif proxy_url.startswith("http://"):
                kwargs["proxy_config"] = GenericProxyConfig(
                    https_url=proxy_url,
                    http_url=proxy_url,
                )
            print(f"  Прокси для transcript-api: {proxy_url}")

        ytt_api = YouTubeTranscriptApi(**kwargs)
        transcript = ytt_api.fetch(video_id, languages=['ru', 'en'])
        text = ' '.join([entry.text for entry in transcript.snippets])
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'&nbsp;', ' ', text)
        text = re.sub(r'&amp;', '&', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    except Exception as e:
        print(f"  transcript-api не сработал: {e}")
        return None

# ============================================================
# Метод 2: yt-dlp (ручные/авто субтитры)
# ============================================================

def clean_vtt(vtt_text):
    """Очищает VTT-субтитры от таймкодов, тегов и дубликатов строк."""
    lines = vtt_text.split('\n')
    cleaned_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith('WEBVTT') or line.startswith('Kind:') or line.startswith('Language:') or line.startswith('Style:'):
            continue
        if '-->' in line:
            continue
        line = re.sub(r'<[^>]+>', '', line)
        line = line.strip()
        if not line:
            continue
        if not cleaned_lines or cleaned_lines[-1] != line:
            cleaned_lines.append(line)
    return '\n'.join(cleaned_lines)

def download_vtt_subtitles(vtt_url):
    """Скачивает и декодирует субтитры по прямой ссылке."""
    try:
        req = urllib.request.Request(
            vtt_url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        )
        with urllib.request.urlopen(req) as response:
            return response.read().decode('utf-8')
    except Exception as e:
        print(f"  Ошибка скачивания VTT: {e}")
        return None

def try_ytdlp_subtitles(url, info):
    """Пробует получить субтитры через yt-dlp."""
    subtitles = info.get('subtitles', {})
    automatic = info.get('automatic_captions', {})
    lang_priority = ['ru', 'en']

    # Ищем ручные субтитры
    for lang in lang_priority:
        if lang in subtitles:
            for fmt in subtitles[lang]:
                if fmt.get('ext') == 'vtt':
                    vtt_url = fmt.get('url')
                    print(f"  Найдены ручные субтитры ({lang}). Скачиваю...")
                    vtt_text = download_vtt_subtitles(vtt_url)
                    if vtt_text:
                        return clean_vtt(vtt_text), lang

    # Любые другие ручные
    if subtitles:
        for lang in subtitles.keys():
            for fmt in subtitles[lang]:
                if fmt.get('ext') == 'vtt':
                    vtt_url = fmt.get('url')
                    print(f"  Найдены ручные субтитры ({lang}). Скачиваю...")
                    vtt_text = download_vtt_subtitles(vtt_url)
                    if vtt_text:
                        return clean_vtt(vtt_text), lang

    # Автосубтитры
    for lang in lang_priority:
        if lang in automatic:
            for fmt in automatic[lang]:
                if fmt.get('ext') == 'vtt':
                    vtt_url = fmt.get('url')
                    print(f"  Найдены автосубтитры ({lang}). Скачиваю...")
                    vtt_text = download_vtt_subtitles(vtt_url)
                    if vtt_text:
                        return clean_vtt(vtt_text), lang

    # Любые автосубтитры
    if automatic:
        for lang in automatic.keys():
            for fmt in automatic[lang]:
                if fmt.get('ext') == 'vtt':
                    vtt_url = fmt.get('url')
                    print(f"  Найдены автосубтитры ({lang}). Скачиваю...")
                    vtt_text = download_vtt_subtitles(vtt_url)
                    if vtt_text:
                        return clean_vtt(vtt_text), lang

    return None, None

# ============================================================
# Метод 3: Локальный faster-whisper
# ============================================================

def try_local_whisper(audio_path):
    """Распознаёт аудио локальным faster-whisper."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("  faster-whisper не установлен.")
        return None

    print("  Запускаю локальный Whisper (base model)...")
    try:
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, info = model.transcribe(audio_path, beam_size=5)
        text_parts = []
        for segment in segments:
            text_parts.append(segment.text)
        text = ' '.join(text_parts)
        text = re.sub(r'\s+', ' ', text).strip()
        print(f"  Локальный Whisper завершён. Язык: {info.language}, символов: {len(text)}")
        return text
    except Exception as e:
        print(f"  Локальный Whisper ошибка: {e}")
        return None

# ============================================================
# Метод 4: Groq Whisper API
# ============================================================

def try_groq_whisper(audio_path, proxy_url=None):
    """Распознаёт аудио через Groq Whisper API."""
    if not groq_api_key:
        print("  GROQ_API_KEY не задан, пропускаю Groq.")
        return None

    print("  Отправляю в Groq Whisper API...")
    try:
        from groq import Groq
        import httpx

        if proxy_url and is_proxy_alive(proxy_url):
            http_client = httpx.Client(proxy=proxy_url)
            client = Groq(api_key=groq_api_key, http_client=http_client)
        else:
            client = Groq(api_key=groq_api_key)

        with open(audio_path, "rb") as file:
            transcription = client.audio.transcriptions.create(
                file=(os.path.basename(audio_path), file.read()),
                model="whisper-large-v3",
                response_format="text",
            )
        print(f"  Groq Whisper завершён. Символов: {len(transcription)}")
        return transcription
    except Exception as e:
        error_str = str(e)
        if "403" in error_str or "Forbidden" in error_str:
            print("  Groq заблокировал (403). Нужен прокси/VPN.")
        else:
            print(f"  Groq ошибка: {e}")
        return None

# ============================================================
# Скачивание аудио
# ============================================================

def download_audio(url, proxy_url=None):
    """Скачивает аудиодорожку через yt-dlp. Возвращает путь к файлу."""
    temp_dir = tempfile.gettempdir()
    audio_template = os.path.join(temp_dir, 'yt_audio_%(id)s.%(ext)s')

    ydl_opts = {
        'format': 'bestaudio[ext=m4a]/bestaudio/worstaudio/best',
        'outtmpl': audio_template,
        'quiet': True,
        'no_warnings': True,
        'socket_timeout': 30,
        'retries': 3,
        'fragment_retries': 3,
    }

    if proxy_url and is_proxy_alive(proxy_url):
        ydl_opts['proxy'] = proxy_url

    print("  Скачиваю аудиодорожку...")
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            audio_info = ydl.extract_info(url, download=True)
            downloaded_file = ydl.prepare_filename(audio_info)
    except Exception as e:
        print(f"  Ошибка скачивания аудио: {e}")
        return None

    if downloaded_file and not os.path.exists(downloaded_file):
        vid = audio_info.get('id', '')
        for f in os.listdir(temp_dir):
            if vid in f and f.startswith('yt_audio_'):
                downloaded_file = os.path.join(temp_dir, f)
                break

    if not downloaded_file or not os.path.exists(downloaded_file):
        print("  Файл аудио не найден.")
        return None

    size_mb = os.path.getsize(downloaded_file) / (1024 * 1024)
    print(f"  Аудио скачано: {size_mb:.2f} MB")
    return downloaded_file

# ============================================================
# Основной конвейер
# ============================================================

def transcribe_youtube(url, force_whisper=False, delay=3):
    print(f"\n{'='*60}")
    print(f"Обработка: {url}")
    print(f"{'='*60}")

    proxy_url = get_registry_proxy()
    if proxy_url:
        alive = is_proxy_alive(proxy_url)
        status = "активен" if alive else "мёртв"
        print(f"Системный прокси: {proxy_url} ({status})")

    # 1. Получаем info через yt-dlp
    print("\n[1/5] Получаю информацию о видео...")
    try:
        with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True}) as ydl:
            info = ydl.extract_info(url, download=False)
            video_title = info.get('title', 'transcription')
            video_id = info.get('id', 'video')
    except Exception as e:
        print(f"  Ошибка: {e}")
        return None, None

    print(f"  Название: {video_title}")
    print(f"  ID: {video_id}")

    safe_title = "".join([c for c in video_title if c.isalpha() or c.isdigit() or c in ' -_']).strip()
    output_filename = f"{safe_title}.txt"

    text_content = None
    source_method = None

    # 2. Пробуем youtube-transcript-api (быстрый способ)
    if not force_whisper:
        print("\n[2/5] Пробую youtube-transcript-api...")
        text_content = try_transcript_api(video_id, proxy_url)
        if text_content:
            source_method = "transcript-api"
            print(f"  УСПЕХ через transcript-api ({len(text_content)} символов)")

    # 3. Пробуем yt-dlp субтитры
    if not text_content and not force_whisper:
        print("\n[3/5] Пробую yt-dlp субтитры...")
        text_content, lang = try_ytdlp_subtitles(url, info)
        if text_content:
            source_method = f"yt-dlp subs ({lang})"
            print(f"  УСПЕХ через yt-dlp subs ({len(text_content)} символов)")

    # 4. Скачиваем аудио для Whisper
    if not text_content:
        print("\n[4/5] Субтитры недоступны. Скачиваю аудио...")
        audio_path = download_audio(url, proxy_url)

        if audio_path:
            file_size = os.path.getsize(audio_path)

            # 4a. Пробуем локальный Whisper (без лимитов)
            print("\n[5a] Пробую локальный faster-whisper...")
            text_content = try_local_whisper(audio_path)
            if text_content:
                source_method = "local-whisper"
                print(f"  УСПЕХ через локальный Whisper ({len(text_content)} символов)")

            # 4b. Если локальный не сработал — Groq API
            if not text_content and groq_api_key:
                if file_size <= 25 * 1024 * 1024:
                    print("\n[5b] Пробую Groq Whisper API...")
                    text_content = try_groq_whisper(audio_path, proxy_url)
                    if text_content:
                        source_method = "groq-whisper"
                        print(f"  УСПЕХ через Groq Whisper ({len(text_content)} символов)")
                else:
                    print(f"  Файл {file_size/(1024*1024):.1f} MB > 25 MB лимит Groq. Пропускаю.")

            # Удаляем временный аудиофайл
            try:
                os.remove(audio_path)
                print("  Временный аудиофайл удалён.")
            except Exception:
                pass
        else:
            print("  Не удалось скачать аудио.")

    # 5. Сохраняем результат
    if text_content:
        try:
            with open(output_filename, "w", encoding="utf-8") as f:
                f.write(text_content)
            print(f"\n[ГОТОВО] {output_filename} ({len(text_content)} символов)")
            print(f"  Метод: {source_method}")
            print(f"\n--- Предпросмотр (500 символов) ---")
            print(text_content[:500] + ("..." if len(text_content) > 500 else ""))
            print("-" * 40)
        except Exception as e:
            print(f"  Ошибка сохранения: {e}")
            return None, None
    else:
        print("\n[ОШИБКА] Не удалось получить транскрипт ни одним способом.")
        return None, None

    # Задержка перед следующим видео (для пакетной обработки)
    if delay > 0:
        print(f"  Пауза {delay} сек...")
        time.sleep(delay)

    return output_filename, text_content

# ============================================================
# Пакетная обработка
# ============================================================

def process_batch(urls, delay=5):
    """Обрабатывает список URL с задержкой между запросами."""
    results = []
    total = len(urls)

    for i, url in enumerate(urls, 1):
        print(f"\n{'#'*60}")
        print(f"# Видео {i}/{total}")
        print(f"{'#'*60}")

        filename, text = transcribe_youtube(url, delay=delay if i < total else 0)
        results.append({
            'url': url,
            'filename': filename,
            'chars': len(text) if text else 0,
            'status': 'ok' if text else 'failed',
        })

    # Итоговая таблица
    print(f"\n{'='*60}")
    print("ИТОГИ ПАКЕТНОЙ ОБРАБОТКИ")
    print(f"{'='*60}")
    ok = sum(1 for r in results if r['status'] == 'ok')
    print(f"Успешно: {ok}/{total}")
    for r in results:
        icon = "OK" if r['status'] == 'ok' else "FAIL"
        print(f"  [{icon}] {r['url']}")
        if r['filename']:
            print(f"       -> {r['filename']} ({r['chars']:,} символов)")

    return results

# ============================================================
# Точка входа
# ============================================================

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Использование:")
        print("  python transcribe.py <URL>                    # Одно видео")
        print("  python transcribe.py <URL1> <URL2> ...        # Несколько видео")
        print("  python transcribe.py --batch urls.txt         # URL-ы из файла")
        print("  python transcribe.py <URL> --force-whisper    # Принудительно через Whisper")
        print("  python transcribe.py <URL> --delay 10         # Задержка между видео (сек)")
        sys.exit(1)

    # Пакетный режим из файла
    if sys.argv[1] == "--batch":
        if len(sys.argv) < 3:
            print("Укажите файл со списком URL")
            sys.exit(1)
        batch_file = sys.argv[2]
        with open(batch_file, 'r', encoding='utf-8') as f:
            urls = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        delay = 5
        if "--delay" in sys.argv:
            delay = int(sys.argv[sys.argv.index("--delay") + 1])
        process_batch(urls, delay=delay)
    else:
        # Одиночный или несколько URL
        urls = []
        force_whisper = "--force-whisper" in sys.argv
        delay = 3
        for arg in sys.argv[1:]:
            if arg.startswith("http"):
                urls.append(arg)
            elif arg == "--delay":
                continue
            elif sys.argv.index(arg) > 0 and sys.argv[sys.argv.index(arg) - 1] == "--delay":
                delay = int(arg)

        if len(urls) == 1:
            transcribe_youtube(urls[0], force_whisper=force_whisper, delay=0)
        elif len(urls) > 1:
            process_batch(urls, delay=delay)
        else:
            print("Укажите URL видео")
            sys.exit(1)
