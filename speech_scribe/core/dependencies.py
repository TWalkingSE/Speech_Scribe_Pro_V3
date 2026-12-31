import importlib.util
from typing import List


class SmartDependencyManager:
    """Gerenciador inteligente de dependências com cache"""

    def __init__(self):
        self.cache = {}
        self.required_deps = {
            'faster_whisper': 'faster-whisper',
            'torch': 'torch',
            'requests': 'requests',
            'numpy': 'numpy',
            'PyQt6': 'PyQt6',
            'psutil': 'psutil',
            'dotenv': 'python-dotenv',
            'deep_translator': 'deep-translator',
            'docx': 'python-docx',
            'pyannote.audio': 'pyannote.audio'
        }

    def check_dependency(self, name: str) -> bool:
        """Verifica se uma dependência está disponível (com cache).
        Usa find_spec para evitar efeitos colaterais de importação (ex: DLL conflicts)."""
        if name in self.cache:
            return self.cache[name]
        try:
            spec = importlib.util.find_spec(name)
            found = spec is not None
            self.cache[name] = found
            return found
        except (ModuleNotFoundError, ValueError):
            self.cache[name] = False
            return False

    def get_missing_dependencies(self) -> List[str]:
        """Retorna lista de dependências ausentes"""
        missing = []
        for dep in self.required_deps:
            if not self.check_dependency(dep):
                missing.append(self.required_deps[dep])
        return missing
