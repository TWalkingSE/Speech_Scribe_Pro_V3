#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🎬 Subtitle Embedder - Speech Scribe Pro V3
Embutir legendas (SRT) em arquivos de vídeo usando FFmpeg
"""

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from speech_scribe.core.audio_io import probe_audio
from speech_scribe.core.exceptions import TranscriptionCancelled
from speech_scribe.utils.files import unique_path
from speech_scribe.utils.logger import logger
from speech_scribe.utils.subtitle_formats import build_cues, format_srt

# Extensões de vídeo suportadas
# Formatos antigos: a cópia legendada sai em MKV, com o som convertido para AAC,
# porque o MKV não aceita o áudio original de muitos celulares (AMR).
_LEGACY_VIDEO = {'.3gp', '.wmv', '.mpg', '.mpeg'}
VIDEO_EXTENSIONS = {'.mp4', '.mkv', '.avi', '.mov', '.webm'} | _LEGACY_VIDEO


@dataclass
class EmbedResult:
    """Resultado da operação de embutir legenda"""
    success: bool
    output_path: str
    srt_path: str
    error: Optional[str] = None


def is_video_file(file_path: str) -> bool:
    """Verifica se o arquivo é um vídeo"""
    return Path(file_path).suffix.lower() in VIDEO_EXTENSIONS


def _find_ffmpeg_path() -> Optional[str]:
    """
    Busca o ffmpeg no sistema, incluindo caminhos comuns de instalação no Windows.
    Retorna o caminho completo do ffmpeg.exe ou None se não encontrado.
    """
    # 1. Verificar no PATH padrão
    found = shutil.which("ffmpeg")
    if found:
        return found

    # 2. Buscar em caminhos comuns de instalação (Windows)
    import glob
    import os

    search_paths = [
        # Winget install location
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe"),
        # Chocolatey
        r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
        # Scoop
        os.path.expandvars(r"%USERPROFILE%\scoop\apps\ffmpeg\current\bin\ffmpeg.exe"),
        # Instalação manual comum
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
        # Winget links
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"),
    ]

    for pattern in search_paths:
        matches = glob.glob(pattern)
        if matches:
            ffmpeg_path = matches[0]
            if os.path.isfile(ffmpeg_path):
                # Adicionar o diretório ao PATH da sessão atual
                ffmpeg_dir = os.path.dirname(ffmpeg_path)
                if ffmpeg_dir not in os.environ.get('PATH', ''):
                    os.environ['PATH'] = ffmpeg_dir + os.pathsep + os.environ.get('PATH', '')
                    logger.info(f"FFmpeg encontrado e adicionado ao PATH da sessão: {ffmpeg_dir}")
                return ffmpeg_path

    return None


def check_ffmpeg() -> bool:
    """Verifica se o FFmpeg está disponível no sistema"""
    return _find_ffmpeg_path() is not None


def get_ffmpeg_path() -> Optional[str]:
    """Retorna o caminho do FFmpeg ou None"""
    return _find_ffmpeg_path()


def generate_srt_file(transcription_result: Dict[str, Any], output_path: Path) -> Path:
    """
    Gera arquivo SRT a partir do resultado da transcrição.

    Args:
        transcription_result: Resultado da transcrição com 'segments'
        output_path: Caminho do arquivo SRT de saída

    Returns:
        Caminho do arquivo SRT gerado
    """
    segments = transcription_result.get('segments', [])

    if not segments:
        # Criar segmento único se não houver segmentos
        segments = [{
            'start': 0,
            'end': transcription_result.get('duration', 5),
            'text': transcription_result.get('text', '')
        }]

    output_path = Path(output_path)
    if output_path.suffix.lower() != '.srt':
        output_path = output_path.with_suffix('.srt')

    output_path.write_text(format_srt(build_cues(segments)), encoding='utf-8')
    logger.info(f"Arquivo SRT gerado: {output_path}")
    return output_path


# Codec de legenda aceito por cada contêiner. AVI não aceita: a saída vira MKV.
_SUBTITLE_CODECS = {'.mp4': 'mov_text', '.mov': 'mov_text', '.mkv': 'srt', '.webm': 'webvtt'}

_ISO_639_2 = {
    'pt': 'por', 'en': 'eng', 'es': 'spa', 'fr': 'fra', 'de': 'deu', 'it': 'ita',
    'ja': 'jpn', 'zh': 'zho', 'zh-CN': 'zho', 'zh-TW': 'zho', 'ko': 'kor', 'ru': 'rus',
}


def _run_ffmpeg(cmd: List[str], cwd: str, duration: float,
                progress_callback: Optional[Callable[[str], None]],
                is_cancelled: Callable[[], bool]) -> str:
    """Executa o FFmpeg informando o andamento. Retorna a mensagem de erro, ou ''."""
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    with tempfile.TemporaryFile() as log:
        process = subprocess.Popen(
            cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log,
            text=True, encoding='utf-8', errors='replace', creationflags=flags,
        )
        try:
            for line in process.stdout:
                if is_cancelled():
                    raise TranscriptionCancelled()
                key, _, value = line.strip().partition('=')
                if key == 'out_time_us' and value.isdigit() and duration > 0 and progress_callback:
                    percent = min(100, int(int(value) / 1e6 / duration * 100))
                    progress_callback(f"Embutindo legenda no vídeo... {percent}%")
            process.wait()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        if process.returncode == 0:
            return ''
        log.seek(0)
        return log.read().decode('utf-8', errors='replace').strip()[-500:] or "erro desconhecido"


def embed_subtitle_in_video(
    video_path: str,
    srt_path: str,
    output_path: Optional[str] = None,
    burn_in: bool = True,
    font_size: int = 24,
    language: str = "",
    progress_callback: Optional[Callable[[str], None]] = None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> EmbedResult:
    """
    Embutir legenda SRT em um arquivo de vídeo usando FFmpeg.

    Args:
        video_path: Caminho do vídeo original
        srt_path: Caminho do arquivo SRT
        output_path: Caminho de saída (opcional, gera um nome livre ao lado do vídeo)
        burn_in: Se True, grava a legenda na imagem (não dá para desligar).
                 Se False, adiciona como faixa que o player liga e desliga.
        font_size: Tamanho da fonte (apenas para burn_in=True)
        language: Idioma da legenda, para identificar a faixa
        progress_callback: Recebe mensagens de andamento
        is_cancelled: Interrompe o FFmpeg quando passar a ser verdadeiro

    Returns:
        EmbedResult com informações do resultado
    """
    video, srt = Path(video_path).resolve(), Path(srt_path).resolve()

    def failure(message: str) -> EmbedResult:
        logger.error(f"Legenda não embutida: {message}")
        return EmbedResult(success=False, output_path="", srt_path=str(srt), error=message)

    if not video.exists():
        return failure(f"Vídeo não encontrado: {video}")
    if not srt.exists():
        return failure(f"Arquivo SRT não encontrado: {srt}")
    ffmpeg = get_ffmpeg_path()
    if not ffmpeg:
        return failure("FFmpeg não encontrado. Instale o FFmpeg e adicione ao PATH.")

    legacy = video.suffix.lower() in _LEGACY_VIDEO
    audio_codec = 'aac' if legacy else 'copy'
    if output_path is None:
        keep = video.suffix.lower() in _SUBTITLE_CODECS or (burn_in and not legacy)
        suffix = video.suffix if keep else '.mkv'
        name = f"{video.stem}{'_legendado' if burn_in else '_com_legenda'}{suffix}"
        output = unique_path(video.with_name(name))
    else:
        output = Path(output_path).resolve()

    base = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostats', '-progress', 'pipe:1', '-y',
            # MPG não traz o tempo de todos os quadros, e o MKV exige
            *(['-fflags', '+genpts'] if legacy else []), '-i', str(video)]
    try:
        duration = probe_audio(video).duration
    except Exception:
        duration = 0.0

    # O filtro 'subtitles' não aceita bem apóstrofos e dois-pontos no caminho. Com uma
    # cópia de nome simples na pasta de trabalho, não há o que escapar.
    with tempfile.TemporaryDirectory(prefix="speech_scribe_") as work:
        shutil.copyfile(srt, Path(work) / 'legenda.srt')
        if burn_in:
            style = f"FontSize={font_size},PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3"
            cmd = [*base, '-vf', f"subtitles=legenda.srt:force_style='{style}'", '-c:a', audio_codec, str(output)]
        else:
            codec = _SUBTITLE_CODECS.get(output.suffix.lower(), 'srt')
            cmd = [*base, '-i', 'legenda.srt', '-map', '0:v', '-map', '0:a?', '-map', '1:0',
                   '-c', 'copy', '-c:a', audio_codec, '-c:s', codec,
                   '-metadata:s:s:0', f"language={_ISO_639_2.get(language, 'und')}",
                   '-disposition:s:0', 'default', str(output)]

        logger.info(f"Executando FFmpeg: {' '.join(cmd)}")
        if progress_callback:
            progress_callback("Embutindo legenda no vídeo...")
        try:
            error = _run_ffmpeg(cmd, work, duration, progress_callback, is_cancelled)
        except TranscriptionCancelled:
            output.unlink(missing_ok=True)
            raise
        except OSError as e:
            return failure(str(e))

    if error or not output.exists():
        output.unlink(missing_ok=True)
        return failure(f"Erro do FFmpeg: {error or 'arquivo de saída não foi gerado'}")

    logger.info(f"Legenda embutida com sucesso: {output}")
    return EmbedResult(success=True, output_path=str(output), srt_path=str(srt))


def embed_subtitle_from_transcription(
    video_path: str,
    transcription_result: Dict[str, Any],
    output_path: Optional[str] = None,
    burn_in: bool = True,
    keep_srt: bool = True,
    **kwargs
) -> EmbedResult:
    """
    Conveniência: gera SRT a partir da transcrição e embute no vídeo.

    Args:
        video_path: Caminho do vídeo original
        transcription_result: Resultado da transcrição
        output_path: Caminho de saída (opcional)
        burn_in: Gravar a legenda na imagem
        keep_srt: Manter arquivo SRT após embutir
        **kwargs: Argumentos extras para embed_subtitle_in_video

    Returns:
        EmbedResult
    """
    video = Path(video_path)
    if not is_video_file(str(video)):
        return EmbedResult(False, "", "", f"Arquivo não é um vídeo suportado: {video.suffix}")

    language = transcription_result.get('translated_to') or transcription_result.get('language', '')
    try:
        srt_path = generate_srt_file(transcription_result, unique_path(video.with_suffix('.srt')))
    except OSError as e:
        return EmbedResult(False, "", "", f"Não foi possível gravar a legenda: {e}")

    try:
        return embed_subtitle_in_video(
            str(video), str(srt_path), output_path, burn_in=burn_in, language=language, **kwargs
        )
    finally:
        if not keep_srt:
            srt_path.unlink(missing_ok=True)


__all__ = [
    'VIDEO_EXTENSIONS',
    'EmbedResult',
    'is_video_file',
    'check_ffmpeg',
    'get_ffmpeg_path',
    'generate_srt_file',
    'embed_subtitle_in_video',
    'embed_subtitle_from_transcription',
]
