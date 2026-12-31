from dataclasses import dataclass, field
from pathlib import Path
from typing import List

# Listas únicas para GUI, lote, microfone e CLI
WHISPER_MODELS = [
    'tiny', 'base', 'small', 'medium', 'large-v2', 'large-v3', 'large-v3-turbo',
]
LANGUAGES = ['auto', 'pt', 'en', 'es', 'fr', 'de', 'it', 'ja', 'zh']


@dataclass
class AppConfig:
    """Configurações centralizadas da aplicação"""
    app_name: str = "Speech Scribe Pro V3"
    version: str = "3.0.0"
    supported_formats: List[str] = field(default_factory=lambda: [
        '.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac',
        '.opus', '.oga', '.amr', '.wma',  # WhatsApp, gravadores e celulares antigos
        '.mp4', '.mkv', '.avi', '.mov', '.webm',
        '.3gp', '.wmv', '.mpg', '.mpeg',
    ])
    cache_dir: Path = field(default_factory=lambda: Path.home() / ".speech_scribe_v3")
    temp_dir: Path = field(default_factory=lambda: Path.home() / ".speech_scribe_v3" / "temp")
    log_dir: Path = field(default_factory=lambda: Path.home() / ".speech_scribe_v3" / "logs")

    def __post_init__(self):
        """Criar diretórios necessários"""
        for directory in [self.cache_dir, self.temp_dir, self.log_dir]:
            directory.mkdir(parents=True, exist_ok=True)
