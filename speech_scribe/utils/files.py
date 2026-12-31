"""Utilidades de arquivos usadas pela interface e pela CLI."""

from pathlib import Path


def unique_path(path: Path) -> Path:
    """Nunca sobrescreve: se 'video.srt' existe, devolve 'video (2).srt'"""
    path = Path(path)
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate


__all__ = ['unique_path']
