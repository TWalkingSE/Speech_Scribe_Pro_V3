#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🧪 Testes da Fase 4 - Speech Scribe Pro V3
Testes para: Exporters
"""


import pytest


class TestExporters:
    """Testes para exportadores"""

    @pytest.fixture
    def sample_data(self):
        """Dados de exemplo"""
        return {
            'text': 'Esta é uma transcrição de teste.',
            'language': 'pt',
            'segments': [
                {'start': 0.0, 'end': 2.0, 'text': 'Esta é uma'},
                {'start': 2.0, 'end': 4.0, 'text': 'transcrição de teste.'}
            ],
            'processing_time': 1.5,
            'model_used': 'small'
        }

    def test_txt_exporter(self, sample_data, tmp_path):
        """Testa exportador TXT"""
        from speech_scribe.core.exporters import TXTExporter

        exporter = TXTExporter()
        output = tmp_path / "output.txt"

        result = exporter.export(sample_data, output)

        assert result.success
        assert output.exists()
        content = output.read_text(encoding='utf-8')
        assert 'teste' in content.lower()

    def test_json_exporter(self, sample_data, tmp_path):
        """Testa exportador JSON"""
        import json

        from speech_scribe.core.exporters import JSONExporter

        exporter = JSONExporter()
        output = tmp_path / "output.json"

        result = exporter.export(sample_data, output)

        assert result.success
        data = json.loads(output.read_text())
        assert 'metadata' in data
        assert 'transcription' in data

    def test_srt_exporter(self, sample_data, tmp_path):
        """Testa exportador SRT"""
        from speech_scribe.core.exporters import SRTExporter

        exporter = SRTExporter()
        output = tmp_path / "output.srt"

        result = exporter.export(sample_data, output)

        assert result.success
        content = output.read_text()
        assert '1\n' in content
        assert '-->' in content

    def test_vtt_exporter(self, sample_data, tmp_path):
        """Testa exportador VTT"""
        from speech_scribe.core.exporters import VTTExporter

        exporter = VTTExporter()
        output = tmp_path / "output.vtt"

        result = exporter.export(sample_data, output)

        assert result.success
        content = output.read_text()
        assert 'WEBVTT' in content

    def test_html_exporter(self, sample_data, tmp_path):
        """Testa exportador HTML"""
        from speech_scribe.core.exporters import HTMLExporter

        exporter = HTMLExporter()
        output = tmp_path / "output.html"

        result = exporter.export(sample_data, output)

        assert result.success
        content = output.read_text(encoding='utf-8')
        assert '<html' in content
        assert 'Speech Scribe' in content

    def test_csv_exporter(self, sample_data, tmp_path):
        """Testa exportador CSV"""
        from speech_scribe.core.exporters import CSVExporter

        exporter = CSVExporter()
        output = tmp_path / "output.csv"

        result = exporter.export(sample_data, output)

        assert result.success
        content = output.read_text()
        assert 'start' in content
        assert 'text' in content


class TestExportManager:
    """Testes para ExportManager"""

    @pytest.fixture
    def manager(self):
        """Fixture de manager"""
        from speech_scribe.core.exporters import ExportManager
        return ExportManager()

    def test_available_formats(self, manager):
        """Testa formatos disponíveis"""
        for key in ('txt', 'json', 'srt', 'vtt', 'docx', 'html', 'csv'):
            assert manager.get_exporter(key) is not None, key

    def test_get_exporter(self, manager):
        """Testa obter exportador"""
        exporter = manager.get_exporter('txt')

        assert exporter is not None
        assert exporter.format_name == "Plain Text"

    def test_get_invalid_exporter(self, manager):
        """Testa exportador inválido"""
        exporter = manager.get_exporter('invalid')

        assert exporter is None

    def test_export(self, manager, tmp_path):
        """Testa exportação via manager"""
        data = {'text': 'Test', 'segments': []}
        output = tmp_path / "test.txt"

        result = manager.export(data, output, 'txt')

        assert result.success
