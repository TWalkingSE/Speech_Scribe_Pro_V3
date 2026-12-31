#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🧪 Testes da Fase 3 - Speech Scribe Pro V3
Testes para: CLI
"""


class TestCLI:
    """Testes para CLI"""

    def test_parser_creation(self):
        """Testa criação do parser"""
        from speech_scribe.cli import create_parser

        parser = create_parser()

        assert parser is not None

    def test_transcribe_args(self):
        """Testa parsing de argumentos de transcrição"""
        from speech_scribe.cli import create_parser

        parser = create_parser()
        args = parser.parse_args(['transcribe', 'audio.mp3', '-m', 'large-v3', '-l', 'pt'])

        assert args.command == 'transcribe'
        assert args.model == 'large-v3'
        assert args.language == 'pt'

    def test_analyze_args(self):
        """Testa parsing de argumentos de análise"""
        from speech_scribe.cli import create_parser

        parser = create_parser()
        args = parser.parse_args(['analyze', 'text.txt', '--sentiment', '--keywords'])

        assert args.command == 'analyze'
        assert args.sentiment is True
        assert args.keywords is True

    def test_status_args(self):
        """Testa parsing de argumentos de status"""
        from speech_scribe.cli import create_parser

        parser = create_parser()
        args = parser.parse_args(['status', '--all'])

        assert args.command == 'status'
        assert args.all is True
