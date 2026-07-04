#!/usr/bin/env python3
"""
Content Factory - Transcript Validator & Preprocessor
=====================================================
Scans, validates, and preprocesses transcripts before n8n pipeline.

Features:
- UTF-8 encoding normalization
- Token/character counting with automatic chunking
- YouTube timestamp and metadata removal
- JSON manifest generation for n8n consumption
- Quality scoring and filtering

Usage:
    python validate_transcripts.py [source_dir] [output_dir]
    
Defaults:
    source_dir = ./transcripts
    output_dir = ./validated
"""

import os
import sys
import json
import re
import hashlib
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, asdict
import logging

# ============================================================
# Configuration
# ============================================================

# Max characters before chunking (500K = safe for Gemini 1.5 Pro 1M context)
MAX_CHARS_PER_CHUNK = 500_000

# Quality thresholds
MIN_QUALITY_SCORE = 0.3
MIN_CONTENT_LENGTH = 100

# Supported encodings (in priority order)
SUPPORTED_ENCODINGS = ['utf-8', 'cp1251', 'latin-1', 'ascii']

# YouTube metadata patterns to remove
YOUTUBE_PATTERNS = [
    # Timestamps: 0:15, 1:23:45, [00:15:30]
    r'\d{1,2}:\d{2}(?::\d{2})?(?!\d)',
    r'\[\d{1,2}:\d{2}(?::\d{2})?\]',
    
    # Music/sound markers
    r'\[Музыка\]',
    r'\[Music\]',
    r'\[Applause\]',
    r'\[Смех\]',
    r'\[Laughter\]',
    r'\[Тишина\]',
    r'\[Silence\]',
    r'\[Звук\]',
    r'\[Sound\]',
    
    # YouTube-specific markers
    r' subscribe\b',
    r' like\b',
    r' comment\b',
    r' notification bell\b',
    r' Patreon\b',
    r' Telegram.*?channel',
    r' link.*?description',
    r' in the description',
    r' below this video',
    
    # Common filler at end
    r'Thanks for watching.*$',
    r'Спасибо за просмотр.*$',
    r'Do not forget to subscribe.*$',
    r'Не забудьте подписаться.*$',
]

# Marketing fluff patterns (Russian)
FLUFF_PATTERNS_RU = [
    r'Приветствую.*?мир',
    r'Добро пожаловать',
    r'С вами был.*?канал',
    r'Подписывайтесь.*?лайк',
    r'Ссылка будет в описании',
    r'Ставьте лайк',
    r'Комментарий.*?подписка',
    r'Оплатить.*?подписку',
    r'Иностранны.*?карта',
    r'Зарубот',
    r'Ссылка.*?описании.*?телеграм',
    r'Присоединяйтесь.*?сообществу',
    r'Каждый.*?у нас.*?стрим',
    r'Ставьте лайк авансом',
    r'Если видео.*?понравится',
    r'Заберёте его обратно',
]

# Filler words (Russian)
FILLER_WORDS_RU = [
    r'\bну\b',
    r'\bкороче\b',
    r'\bвот\b',
    r'\bээ\b',
    r'\bмм\b',
    r'\bто есть\b',
    r'\bполучается\b',
    r'\bкак бы\b',
    r'\bсобственно\b',
    r'\bкстати\b',
    r'\bскажем\b',
    r'\bв общем\b',
]

# ============================================================
# Data Classes
# ============================================================

@dataclass
class TranscriptChunk:
    """Single chunk of a transcript."""
    chunk_id: int
    file_name: str
    chunk_file: str
    original_length: int
    chunk_length: int
    char_count: int
    estimated_tokens: int
    quality_score: float
    topics: List[str]
    has_code: bool
    has_commands: bool
    has_config: bool
    
@dataclass
class ValidationResult:
    """Validation result for a single file."""
    file_name: str
    file_path: str
    status: str  # valid, chunked, error, skipped
    original_encoding: str
    final_encoding: str
    original_chars: int
    processed_chars: int
    chunks_count: int
    quality_score: float
    error_message: Optional[str]
    chunk_files: List[str]
    metadata: Dict

@dataclass
class ValidationManifest:
    """Manifest of all validated files for n8n."""
    validation_id: str
    timestamp: str
    source_directory: str
    total_files: int
    valid_files: int
    chunked_files: int
    error_files: int
    skipped_files: int
    files: List[ValidationResult]
    stats: Dict

# ============================================================
# Logger Setup
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('validation.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

# ============================================================
# Core Functions
# ============================================================

def detect_encoding(file_path: Path) -> str:
    """Detect file encoding with fallback chain."""
    for encoding in SUPPORTED_ENCODINGS:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                f.read(1024)  # Read small sample
            return encoding
        except (UnicodeDecodeError, UnicodeError):
            continue
    return 'utf-8'  # Default fallback

def read_and_normalize(file_path: Path) -> Tuple[str, str]:
    """Read file with encoding detection and normalize to UTF-8."""
    detected_encoding = detect_encoding(file_path)
    
    try:
        with open(file_path, 'r', encoding=detected_encoding, errors='replace') as f:
            content = f.read()
        return content, detected_encoding
    except Exception as e:
        logger.error(f"Failed to read {file_path}: {e}")
        raise

def clean_youtube_metadata(text: str) -> str:
    """Remove YouTube-specific metadata and markers."""
    cleaned = text
    
    for pattern in YOUTUBE_PATTERNS:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE | re.MULTILINE)
    
    return cleaned

def clean_fluff(text: str) -> str:
    """Remove marketing fluff and filler words."""
    cleaned = text
    
    # Remove fluff phrases
    for pattern in FLUFF_PATTERNS_RU:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
    
    # Remove filler words
    for pattern in FILLER_WORDS_RU:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
    
    # Remove repeated words
    cleaned = re.sub(r'(\b\w+\b)\s+\1+', r'\1', cleaned)
    
    # Remove multiple spaces
    cleaned = re.sub(r'\s+', ' ', cleaned)
    
    # Remove empty lines
    cleaned = re.sub(r'\n\s*\n', '\n', cleaned)
    
    return cleaned.strip()

def remove_timestamps(text: str) -> str:
    """Remove timestamps from transcript."""
    # Format: 00:15:30 or 0:15 or [00:15:30]
    text = re.sub(r'\[?\d{1,2}:\d{2}(?::\d{2})?\]?', '', text)
    
    # Format: (00:15:30)
    text = re.sub(r'\(\d{1,2}:\d{2}(?::\d{2})?\)', '', text)
    
    # Lines that are only timestamps
    text = re.sub(r'^\s*\d{1,2}:\d{2}(?::\d{2})?\s*$', '', text, flags=re.MULTILINE)
    
    return text

def calculate_quality_score(text: str, file_name: str) -> float:
    """Calculate quality score based on content characteristics."""
    score = 0.5  # Base score
    
    # Length factor
    length = len(text)
    if length > 10000:
        score += 0.1
    if length > 50000:
        score += 0.1
    if length < 500:
        score -= 0.2
    
    # Content indicators
    has_code = bool(re.search(r'```|`[^`]+`', text))
    has_commands = bool(re.search(r'^\$\s|^\#\s|sudo |apt |npm |pip |docker ', text, re.MULTILINE))
    has_config = bool(re.search(r'\{[^}]+\}|\[[^\]]+\]|=[^\n]+', text))
    has_technical = bool(re.search(r'API|SDK|HTTP|JSON|YAML|Docker|n8n|PostgreSQL|Redis', text, re.IGNORECASE))
    
    if has_code:
        score += 0.1
    if has_commands:
        score += 0.1
    if has_config:
        score += 0.1
    if has_technical:
        score += 0.1
    
    # Penalize if too much fluff
    fluff_ratio = len(re.findall(r'ну|короче|вот|кстати', text, re.IGNORECASE)) / max(length, 1)
    if fluff_ratio > 0.01:
        score -= 0.1
    
    return max(0.0, min(1.0, score))

def extract_topics(text: str) -> List[str]:
    """Extract key topics from text."""
    topics = []
    
    topic_patterns = {
        'vpn': r'VPN|VLESS|3X-UI|sing-box|proxy|прокси',
        'api': r'API|endpoint|HTTP|REST|GraphQL',
        'n8n': r'n8n|workflow|автоматизация',
        'database': r'PostgreSQL|Redis|MongoDB|SQLite|БД',
        'telegram': r'Telegram|бот|Bot|API Telegram',
        'ai': r'AI|ИИ|GPT|Claude|Gemini|нейросеть|LLM',
        'docker': r'Docker|container|контейнер|compose',
        'security': r'безопасность|шифрование|VPN|authentication',
        'code': r'Python|JavaScript|TypeScript|Bash|shell',
    }
    
    for topic, pattern in topic_patterns.items():
        if re.search(pattern, text, re.IGNORECASE):
            topics.append(topic)
    
    return topics if topics else ['general']

def estimate_tokens(text: str) -> int:
    """Estimate token count (rough: 1 token ≈ 4 chars for Russian)."""
    return len(text) // 4

def chunk_text(text: str, max_chars: int, file_name: str) -> List[Tuple[str, int]]:
    """Split text into chunks at logical boundaries."""
    if len(text) <= max_chars:
        return [(text, 1)]
    
    chunks = []
    sentences = re.split(r'(?<=[.!?])\s+', text)
    
    current_chunk = ""
    chunk_num = 1
    
    for sentence in sentences:
        if len(current_chunk) + len(sentence) > max_chars:
            if current_chunk:
                chunks.append((current_chunk, chunk_num))
                chunk_num += 1
                current_chunk = ""
        
        current_chunk += sentence + " "
    
    if current_chunk.strip():
        chunks.append((current_chunk.strip(), chunk_num))
    
    return chunks if chunks else [(text[:max_chars], 1)]

def save_chunk(chunk_text: str, original_name: str, chunk_num: int, output_dir: Path) -> str:
    """Save chunk to file."""
    stem = Path(original_name).stem
    chunk_filename = f"{stem}_part{chunk_num}.txt"
    chunk_path = output_dir / chunk_filename
    
    with open(chunk_path, 'w', encoding='utf-8') as f:
        f.write(chunk_text)
    
    return chunk_filename

def validate_single_file(file_path: Path, output_dir: Path) -> ValidationResult:
    """Validate and preprocess a single transcript file."""
    logger.info(f"Processing: {file_path.name}")
    
    result = ValidationResult(
        file_name=file_path.name,
        file_path=str(file_path),
        status='pending',
        original_encoding='unknown',
        final_encoding='utf-8',
        original_chars=0,
        processed_chars=0,
        chunks_count=0,
        quality_score=0.0,
        topics=[],
        error_message=None,
        chunk_files=[],
        metadata={}
    )
    
    try:
        # Read with encoding detection
        content, detected_encoding = read_and_normalize(file_path)
        result.original_encoding = detected_encoding
        result.original_chars = len(content)
        
        # Skip empty files
        if not content.strip():
            result.status = 'skipped'
            result.error_message = 'Empty file'
            return result
        
        # Skip non-text files
        if len(content) < MIN_CONTENT_LENGTH:
            result.status = 'skipped'
            result.error_message = f'Too short ({len(content)} chars)'
            return result
        
        # Clean content
        cleaned = clean_youtube_metadata(content)
        cleaned = remove_timestamps(cleaned)
        cleaned = clean_fluff(cleaned)
        
        result.processed_chars = len(cleaned)
        
        # Calculate quality score
        result.quality_score = calculate_quality_score(cleaned, file_path.name)
        
        # Skip low quality
        if result.quality_score < MIN_QUALITY_SCORE:
            result.status = 'skipped'
            result.error_message = f'Low quality score: {result.quality_score:.2f}'
            return result
        
        # Extract topics
        result.topics = extract_topics(cleaned)
        
        # Check if chunking needed
        if len(cleaned) > MAX_CHARS_PER_CHUNK:
            logger.info(f"  Chunking required: {len(cleaned)} chars > {MAX_CHARS_PER_CHUNK}")
            
            chunks = chunk_text(cleaned, MAX_CHARS_PER_CHUNK, file_path.name)
            result.chunks_count = len(chunks)
            
            for chunk_text_content, chunk_num in chunks:
                chunk_filename = save_chunk(chunk_text_content, file_path.name, chunk_num, output_dir)
                result.chunk_files.append(chunk_filename)
            
            result.status = 'chunked'
        else:
            # Save as single file
            output_file = output_dir / file_path.name
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(cleaned)
            
            result.chunk_files.append(file_path.name)
            result.chunks_count = 1
            result.status = 'valid'
        
        # Extract metadata
        result.metadata = {
            'has_code': bool(re.search(r'```|`[^`]+`', cleaned)),
            'has_commands': bool(re.search(r'^\$\s|sudo |apt |npm |pip |docker ', cleaned, re.MULTILINE)),
            'has_config': bool(re.search(r'\{[^}]+\}|\[[^\]]+\]', cleaned)),
            'estimated_tokens': estimate_tokens(cleaned),
            'word_count': len(cleaned.split()),
        }
        
    except Exception as e:
        result.status = 'error'
        result.error_message = str(e)
        logger.error(f"  Error processing {file_path.name}: {e}")
    
    return result

def generate_manifest(results: List[ValidationResult], source_dir: str) -> ValidationManifest:
    """Generate validation manifest for n8n."""
    valid_count = sum(1 for r in results if r.status == 'valid')
    chunked_count = sum(1 for r in results if r.status == 'chunked')
    error_count = sum(1 for r in results if r.status == 'error')
    skipped_count = sum(1 for r in results if r.status == 'skipped')
    
    # Calculate total stats
    total_chars = sum(r.processed_chars for r in results)
    total_chunks = sum(r.chunks_count for r in results)
    avg_quality = sum(r.quality_score for r in results) / max(len(results), 1)
    
    manifest = ValidationManifest(
        validation_id=hashlib.md5(datetime.now().isoformat().encode()).hexdigest()[:12],
        timestamp=datetime.now().isoformat(),
        source_directory=source_dir,
        total_files=len(results),
        valid_files=valid_count,
        chunked_files=chunked_count,
        error_files=error_count,
        skipped_files=skipped_count,
        files=[r for r in results if r.status in ('valid', 'chunked')],
        stats={
            'total_chars': total_chars,
            'total_chunks': total_chunks,
            'average_quality': round(avg_quality, 3),
            'processing_time_seconds': 0,  # Will be updated
        }
    )
    
    return manifest

def save_manifest(manifest: ValidationManifest, output_dir: Path) -> Path:
    """Save manifest as JSON."""
    manifest_path = output_dir / 'validation_manifest.json'
    
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(asdict(manifest), f, ensure_ascii=False, indent=2)
    
    return manifest_path

def print_summary(manifest: ValidationManifest):
    """Print validation summary."""
    print("\n" + "=" * 60)
    print("VALIDATION SUMMARY")
    print("=" * 60)
    print(f"Validation ID: {manifest.validation_id}")
    print(f"Timestamp: {manifest.timestamp}")
    print(f"Source Directory: {manifest.source_directory}")
    print("-" * 60)
    print(f"Total Files: {manifest.total_files}")
    print(f"Valid Files: {manifest.valid_files}")
    print(f"Chunked Files: {manifest.chunked_files}")
    print(f"Error Files: {manifest.error_files}")
    print(f"Skipped Files: {manifest.skipped_files}")
    print("-" * 60)
    print(f"Total Characters: {manifest.stats['total_chars']:,}")
    print(f"Total Chunks: {manifest.stats['total_chunks']}")
    print(f"Average Quality: {manifest.stats['average_quality']:.2f}")
    print("=" * 60)
    
    if manifest.files:
        print("\nVALID FILES:")
        for f in manifest.files:
            status_icon = "✓" if f.status == 'valid' else "⚡"
            print(f"  {status_icon} {f.file_name} ({f.processed_chars:,} chars, quality: {f.quality_score:.2f})")
            if f.chunk_files:
                for cf in f.chunk_files:
                    print(f"    → {cf}")

# ============================================================
# Main Entry Point
# ============================================================

def main():
    """Main validation pipeline."""
    # Parse arguments
    source_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('./transcripts')
    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('./validated')
    
    # Validate source directory
    if not source_dir.exists():
        logger.error(f"Source directory does not exist: {source_dir}")
        logger.info("Creating sample directory structure...")
        source_dir.mkdir(parents=True, exist_ok=True)
        print(f"\nPlease place your transcript .txt files in: {source_dir}")
        print("Then run this script again.")
        sys.exit(1)
    
    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Source: {source_dir}")
    logger.info(f"Output: {output_dir}")
    
    # Find all text files
    txt_files = list(source_dir.glob('*.txt'))
    txt_files = [f for f in txt_files if f.name not in ('requirements.txt', '.gitignore')]
    
    if not txt_files:
        logger.warning(f"No .txt files found in {source_dir}")
        sys.exit(0)
    
    logger.info(f"Found {len(txt_files)} transcript files")
    
    # Process each file
    start_time = datetime.now()
    results = []
    
    for file_path in txt_files:
        result = validate_single_file(file_path, output_dir)
        results.append(result)
    
    # Calculate processing time
    processing_time = (datetime.now() - start_time).total_seconds()
    
    # Generate manifest
    manifest = generate_manifest(results, str(source_dir))
    manifest.stats['processing_time_seconds'] = round(processing_time, 2)
    
    # Save manifest
    manifest_path = save_manifest(manifest, output_dir)
    
    # Print summary
    print_summary(manifest)
    
    logger.info(f"\nManifest saved to: {manifest_path}")
    logger.info(f"Validation completed in {processing_time:.2f} seconds")
    
    # Exit code based on results
    if manifest.error_files > 0:
        logger.warning(f"Completed with {manifest.error_files} errors")
        sys.exit(1)
    else:
        logger.info("Validation completed successfully")
        sys.exit(0)

if __name__ == '__main__':
    main()
