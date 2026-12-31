#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
📤 Sistema de Exportação Avançado - Speech Scribe Pro V3
Suporte a múltiplos formatos de exportação
"""

import csv
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from speech_scribe.core.timed_text import (
    DEFAULT_INTERVAL,
    FLAG_LOW_CONFIDENCE,
    FLAG_POSSIBLE_HALLUCINATION,
    MODE_PLAIN,
    MODE_SENTENCE,
    MODE_WORD,
    UNKNOWN_SPEAKER,
    build_blocks,
    format_clock,
    is_edited,
    render,
    time_labels,
    visible_segments,
)
from speech_scribe.utils.logger import logger
from speech_scribe.utils.subtitle_formats import build_cues, format_srt, format_vtt


@dataclass
class ExportResult:
    """Resultado de uma exportação"""
    success: bool
    output_path: str
    format: str
    size_bytes: int
    error: Optional[str] = None


class BaseExporter(ABC):
    """
    Classe base para exportadores.

    Opções comuns aos formatos de texto:
        include_timestamps: mostra os tempos
        mode: 'frase', 'paragrafo', 'intervalo' ou 'palavra'
        interval: segundos entre marcadores no modo 'intervalo'
        include_metadata: dados do arquivo e da transcrição
        mark_doubts: destaca trechos duvidosos ainda não conferidos
    """

    @property
    @abstractmethod
    def format_name(self) -> str:
        """Nome do formato"""

    @property
    @abstractmethod
    def file_extension(self) -> str:
        """Extensão do arquivo"""

    @abstractmethod
    def _write(self, data: Dict[str, Any], path: Path, options: Dict[str, Any]):
        """Grava o arquivo. Exceções viram ExportResult com erro."""

    def export(self, data: Dict[str, Any], output_path: Path, **options) -> ExportResult:
        """Exporta os dados da transcrição para output_path."""
        path = self._ensure_extension(Path(output_path))
        try:
            self._write(data, path, options)
            return ExportResult(True, str(path), self.format_name, path.stat().st_size)
        except Exception as e:
            return ExportResult(False, str(path), self.format_name, 0, str(e))

    def _ensure_extension(self, path: Path) -> Path:
        """Garante que o arquivo tem a extensão correta"""
        if path.suffix.lower() != self.file_extension.lower():
            # Acrescenta em vez de trocar: 'reunião 12.05' não pode virar 'reunião 12.txt'
            path = path.with_name(path.name + self.file_extension)
        return path


# ================================
# Conteúdo comum
# ================================

def _wants_timing(data: Dict[str, Any], options: Dict[str, Any], default: bool) -> bool:
    return bool(
        options.get('include_timestamps', default)
        and data.get('segments')
        and options.get('mode') != MODE_PLAIN
    )


def _blocks(data: Dict[str, Any], options: Dict[str, Any]) -> Tuple[List[dict], str]:
    mode = options.get('mode', MODE_SENTENCE)
    return build_blocks(data['segments'], mode, options.get('interval', DEFAULT_INTERVAL)), mode


def metadata_rows(data: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Dados de identificação, só com o que realmente existe no resultado."""
    source = data.get('source') or {}
    rows = []
    if source.get('file'):
        rows.append(("Arquivo", Path(source['file']).name))
    if source.get('sha256'):
        rows.append(("SHA-256", source['sha256']))
    if data.get('duration'):
        rows.append(("Duração", format_clock(data['duration'])))
    if data.get('language'):
        rows.append(("Idioma", data['language']))
    if data.get('translated_to'):
        rows.append(("Traduzido para", data['translated_to']))
    if data.get('model_used'):
        rows.append(("Modelo", f"Whisper {data['model_used']}"))
    if source.get('transcribed_at'):
        rows.append(("Transcrito em", _format_date(source['transcribed_at'])))
    rows.append(("Exportado em", datetime.now().strftime('%d/%m/%Y %H:%M')))

    segments = visible_segments(data.get('segments') or [])
    if segments:
        reviewed = sum(bool(s.get('reviewed')) for s in segments)
        edited = sum(is_edited(s) for s in segments)
        rows.append((
            "Conferência",
            f"{reviewed} de {len(segments)} frases conferidas, {edited} corrigidas à mão",
        ))
    return rows


def _format_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime('%d/%m/%Y %H:%M')
    except ValueError:
        return iso


def is_doubtful(segment: dict) -> bool:
    """Trecho sinalizado que ninguém conferiu nem corrigiu ainda"""
    flags = segment.get('flags', [])
    return (
        (FLAG_LOW_CONFIDENCE in flags or FLAG_POSSIBLE_HALLUCINATION in flags)
        and not segment.get('reviewed') and not is_edited(segment)
    )


# ================================
# Formatos
# ================================

class TXTExporter(BaseExporter):
    """Exportador para texto simples"""

    format_name = "Plain Text"
    file_extension = ".txt"

    def _write(self, data, path, options):
        if _wants_timing(data, options, default=False):
            text = render(data['segments'], options.get('mode', MODE_SENTENCE),
                          options.get('interval', DEFAULT_INTERVAL))
        else:
            text = data.get('text', '')
        if options.get('include_metadata', False):
            header = '\n'.join(f"{name}: {value}" for name, value in metadata_rows(data))
            text = f"{header}\n\n{text}"
        path.write_text(text, encoding='utf-8')


class JSONExporter(BaseExporter):
    """Exportador para JSON"""

    format_name = "JSON"
    file_extension = ".json"

    def _write(self, data, path, options):
        export_data = {
            'metadata': {
                'exported_at': datetime.now().isoformat(),
                'format_version': '1.1',
                'generator': 'Speech Scribe Pro V3'
            },
            'transcription': data
        }
        path.write_text(
            json.dumps(export_data, ensure_ascii=False, indent=options.get('indent', 2)),
            encoding='utf-8',
        )


def _cues(data: Dict[str, Any]) -> List[dict]:
    segments = data.get('segments')
    if not segments:
        raise ValueError("esta transcrição não tem tempos, então não é possível gerar legenda")
    return build_cues(segments)


class SRTExporter(BaseExporter):
    """Exportador para legendas SRT"""

    format_name = "SubRip (SRT)"
    file_extension = ".srt"

    def _write(self, data, path, options):
        path.write_text(format_srt(_cues(data)), encoding='utf-8')


class VTTExporter(BaseExporter):
    """Exportador para legendas WebVTT"""

    format_name = "WebVTT"
    file_extension = ".vtt"

    def _write(self, data, path, options):
        header = None
        if options.get('include_metadata', True):
            header = ["NOTE Generated by Speech Scribe Pro V3"]
        content = format_vtt(_cues(data), header, cue_ids=options.get('include_cue_ids', True))
        path.write_text(content, encoding='utf-8')


class DOCXExporter(BaseExporter):
    """Exportador para Microsoft Word"""

    format_name = "Microsoft Word"
    file_extension = ".docx"

    def _write(self, data, path, options):
        try:
            from docx import Document
            from docx.enum.text import WD_ALIGN_PARAGRAPH
        except ImportError as e:
            raise RuntimeError("python-docx não instalado. Execute: pip install python-docx") from e

        doc = Document()
        doc.add_heading('Transcrição', 0).alignment = WD_ALIGN_PARAGRAPH.CENTER

        if options.get('include_metadata', True):
            table = doc.add_table(rows=0, cols=2)
            for name, value in metadata_rows(data):
                cells = table.add_row().cells
                cells[0].paragraphs[0].add_run(name).bold = True
                cells[1].text = value
            self.set_widths(table, [3.5, 12.5])
            doc.add_paragraph()

        if _wants_timing(data, options, default=False):
            blocks, mode = _blocks(data, options)
            if mode == MODE_WORD:
                doc.add_paragraph(render(data['segments'], mode))
            else:
                self._add_timed_table(doc, data['segments'], blocks, mode, options)
        else:
            doc.add_paragraph(data.get('text', ''))

        if options.get('include_stats', False):
            text = data.get('text', '')
            doc.add_heading('Estatísticas', level=1)
            doc.add_paragraph(f"Palavras: {len(text.split())}")
            doc.add_paragraph(f"Caracteres: {len(text)}")
            self._add_speaking_time(doc, visible_segments(data.get('segments') or []))

        doc.save(str(path))

    def _add_timed_table(self, doc, segments, blocks, mode, options):
        from docx.enum.text import WD_COLOR_INDEX
        from docx.oxml import OxmlElement

        has_speakers = any(b['speaker'] for b in blocks)
        mark = options.get('mark_doubts', False) and mode == MODE_SENTENCE
        headers = ["Tempo", "Orador", "Fala"] if has_speakers else ["Tempo", "Fala"]

        table = doc.add_table(rows=1, cols=len(headers))
        table.style = 'Table Grid'
        for cell, title in zip(table.rows[0].cells, headers):
            cell.paragraphs[0].add_run(title).bold = True
        # Repete o cabeçalho em cada página
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))

        marked = False
        for label, block in zip(time_labels(blocks, mode), blocks):
            cells = table.add_row().cells
            cells[0].text = label
            if has_speakers:
                cells[1].text = block['speaker'] or UNKNOWN_SPEAKER
            run = cells[-1].paragraphs[0].add_run(block['text'])
            if mark and is_doubtful(segments[block['segments'][0]]):
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
                marked = True

        self.set_widths(table, [3.9, 3.0, 9.1] if has_speakers else [3.9, 12.1])
        if marked:
            doc.add_paragraph()
            doc.add_paragraph("Em amarelo: trechos com baixa confiança do modelo, ainda não conferidos.")

    @staticmethod
    def _add_speaking_time(doc, segments):
        """Calculado na hora, para refletir oradores renomeados ou corrigidos"""
        seconds: Dict[str, float] = {}
        words: Dict[str, int] = {}
        for seg in segments:
            name = seg.get('speaker') or UNKNOWN_SPEAKER
            seconds[name] = seconds.get(name, 0) + seg['end'] - seg['start']
            words[name] = words.get(name, 0) + len(seg['text'].split())
        if not any(seg.get('speaker') for seg in segments):
            return
        table = doc.add_table(rows=1, cols=4)
        table.style = 'Table Grid'
        for cell, title in zip(table.rows[0].cells, ("Orador", "Tempo de fala", "Participação", "Palavras")):
            cell.paragraphs[0].add_run(title).bold = True
        total = sum(seconds.values()) or 1
        for name, value in seconds.items():
            row = (name, format_clock(value), f"{value / total:.0%}", str(words[name]))
            for cell, text in zip(table.add_row().cells, row):
                cell.text = text

    @staticmethod
    def set_widths(table, widths_cm: List[float]):
        from docx.shared import Cm

        table.autofit = False
        for column, width in zip(table.columns, widths_cm):
            column.width = Cm(width)
        for row in table.rows:
            for cell, width in zip(row.cells, widths_cm):
                cell.width = Cm(width)


class HTMLExporter(BaseExporter):
    """Exportador para HTML"""

    format_name = "HTML"
    file_extension = ".html"

    _CSS = """
        body { font-family: 'Segoe UI', Arial, sans-serif; max-width: 860px; margin: 0 auto; padding: 24px; line-height: 1.5; }
        h1 { border-bottom: 2px solid #0078d4; padding-bottom: 8px; }
        dl { display: grid; grid-template-columns: max-content 1fr; gap: 2px 16px; font-size: 14px; }
        dt { font-weight: bold; } dd { margin: 0; overflow-wrap: anywhere; }
        .segment { display: grid; grid-template-columns: 11.5em 1fr; gap: 12px; padding: 6px 0; border-top: 1px solid #8883; }
        .timestamp { font-family: Consolas, monospace; font-size: 13px; opacity: .75; }
        .speaker { font-weight: bold; } .text { white-space: pre-line; }
        .doubt { background: #ffe06699; }
        @media (prefers-color-scheme: dark) { body { background: #1e1e1e; color: #ddd; } .doubt { background: #7a610099; } }
        @media (max-width: 560px) { .segment { grid-template-columns: 1fr; gap: 0; } }
    """

    def _write(self, data, path, options):
        parts = []
        if options.get('include_metadata', True):
            rows = ''.join(f"<dt>{escape(n)}</dt><dd>{escape(v)}</dd>" for n, v in metadata_rows(data))
            parts.append(f"<dl>{rows}</dl>")

        if _wants_timing(data, options, default=True):
            blocks, mode = _blocks(data, options)
            mark = options.get('mark_doubts', False) and mode == MODE_SENTENCE
            for label, block in zip(time_labels(blocks, mode), blocks):
                speaker = f'<span class="speaker">{escape(block["speaker"])}:</span> ' if block['speaker'] else ''
                doubt = ' doubt' if mark and is_doubtful(data['segments'][block['segments'][0]]) else ''
                parts.append(
                    f'<div class="segment"><span class="timestamp">{label}</span>'
                    f'<span class="text{doubt}">{speaker}{escape(block["text"])}</span></div>'
                )
        else:
            parts.append(f'<p class="text">{escape(data.get("text", ""))}</p>')

        content = '\n'.join(parts)
        path.write_text(f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Transcrição - Speech Scribe Pro V3</title>
    <style>{self._CSS}</style>
</head>
<body>
<h1>Transcrição</h1>
{content}
</body>
</html>""", encoding='utf-8')


class CSVExporter(BaseExporter):
    """Exportador para CSV (segmentos)"""

    format_name = "CSV"
    file_extension = ".csv"

    def _write(self, data, path, options):
        segments = visible_segments(data.get('segments') or [])
        if not segments:
            raise ValueError("esta transcrição não tem tempos para exportar em CSV")
        has_speakers = any(s.get('speaker') for s in segments)

        # utf-8-sig: sem a marca, o Excel mostra os acentos errados
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f, delimiter=options.get('delimiter', ','))
            writer.writerow(['index', 'start', 'end', *(['speaker'] if has_speakers else []), 'text'])
            for i, seg in enumerate(segments, 1):
                writer.writerow([
                    i, format_clock(seg['start'], millis=True), format_clock(seg['end'], millis=True),
                    *([seg.get('speaker') or UNKNOWN_SPEAKER] if has_speakers else []),
                    seg['text'].strip(),
                ])


class ExportManager:
    """Gerenciador de exportação"""

    def __init__(self):
        self._exporters: Dict[str, BaseExporter] = {}
        self._register_default_exporters()

    def _register_default_exporters(self):
        """Registra exportadores padrão"""
        self.register_exporter('txt', TXTExporter())
        self.register_exporter('json', JSONExporter())
        self.register_exporter('srt', SRTExporter())
        self.register_exporter('vtt', VTTExporter())
        self.register_exporter('html', HTMLExporter())
        self.register_exporter('csv', CSVExporter())
        self.register_exporter('docx', DOCXExporter())

    def register_exporter(self, format_key: str, exporter: BaseExporter):
        """Registra um exportador"""
        self._exporters[format_key.lower()] = exporter
        logger.debug(f"Exportador registrado: {format_key}")

    def get_exporter(self, format_key: str) -> Optional[BaseExporter]:
        """Obtém exportador por formato"""
        return self._exporters.get(format_key.lower())

    def export(self, data: Dict[str, Any], output_path: Path,
               format_key: str, **options) -> ExportResult:
        """
        Exporta dados.
        
        Args:
            data: Dados da transcrição
            output_path: Caminho de saída
            format_key: Formato de exportação
            **options: Opções do formato
        """
        exporter = self.get_exporter(format_key)

        if exporter is None:
            return ExportResult(
                success=False,
                output_path=str(output_path),
                format=format_key,
                size_bytes=0,
                error=f"Formato não suportado: {format_key}"
            )

        result = exporter.export(data, output_path, **options)

        if result.success:
            logger.info(f"✅ Exportado: {result.output_path} ({result.format})")
        else:
            logger.error(f"❌ Erro na exportação: {result.error}")

        return result


# Instância singleton
_export_manager: Optional[ExportManager] = None


def get_export_manager() -> ExportManager:
    """Obtém gerenciador de exportação singleton"""
    global _export_manager
    if _export_manager is None:
        _export_manager = ExportManager()
    return _export_manager


__all__ = [
    'BaseExporter',
    'TXTExporter',
    'JSONExporter',
    'SRTExporter',
    'VTTExporter',
    'DOCXExporter',
    'HTMLExporter',
    'CSVExporter',
    'ExportResult',
    'is_doubtful',
    'ExportManager',
    'get_export_manager',
]
