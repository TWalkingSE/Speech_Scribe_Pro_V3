#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🌐 Translator - Speech Scribe Pro V3
Tradução integrada usando deep-translator
"""

from typing import Callable, Dict, List, Optional

from speech_scribe.core.timed_text import plain_text
from speech_scribe.utils.logger import logger

# Idiomas suportados com nomes legíveis
SUPPORTED_LANGUAGES = {
    'pt': 'Português',
    'en': 'English',
    'es': 'Español',
    'fr': 'Français',
    'de': 'Deutsch',
    'it': 'Italiano',
    'ja': '日本語',
    'zh-CN': '中文 (简体)',
    'zh-TW': '中文 (繁體)',
    'ko': '한국어',
    'ru': 'Русский',
    'ar': 'العربية',
    'hi': 'हिन्दी',
    'nl': 'Nederlands',
    'pl': 'Polski',
    'tr': 'Türkçe',
    'vi': 'Tiếng Việt',
    'th': 'ไทย',
    'id': 'Bahasa Indonesia',
    'sv': 'Svenska',
    'da': 'Dansk',
    'no': 'Norsk',
    'fi': 'Suomi',
    'cs': 'Čeština',
    'el': 'Ελληνικά',
    'he': 'עברית',
    'uk': 'Українська',
    'ro': 'Română',
    'hu': 'Magyar',
}

# Códigos do Whisper e da interface que o Google Tradutor espera de outra forma
_GOOGLE_CODES = {'zh': 'zh-CN', 'he': 'iw', 'jw': 'jv', 'nn': 'no'}


class TranscriptionTranslator:
    """Tradutor de transcrições usando múltiplos backends"""

    def __init__(self):
        self.available = self._check_availability()
        self.translator = None
        self._init_translator()

    def _check_availability(self) -> bool:
        """Verifica se deep-translator está disponível"""
        try:
            from deep_translator import GoogleTranslator
            return True
        except ImportError:
            logger.warning("deep-translator não disponível. Instale com: pip install deep-translator")
            return False

    def _init_translator(self):
        """Inicializa tradutor"""
        if self.available:
            try:
                from deep_translator import GoogleTranslator
                self.translator = GoogleTranslator
                logger.info("Tradutor inicializado com sucesso")
            except Exception as e:
                logger.error(f"Erro ao inicializar tradutor: {e}")
                self.available = False

    def translate_text(self, text: str, source_lang: str = 'auto',
                       target_lang: str = 'en') -> Optional[str]:
        """
        Traduz texto para idioma alvo
        
        Args:
            text: Texto a traduzir
            source_lang: Idioma de origem ('auto' para detecção automática)
            target_lang: Idioma de destino
            
        Returns:
            Texto traduzido ou None se falhar
        """
        if not self.available or not self.translator:
            logger.error("Tradutor não disponível")
            return None

        if not text or not text.strip():
            return text

        try:
            translator = self.translator(
                source=_GOOGLE_CODES.get(source_lang, source_lang),
                target=_GOOGLE_CODES.get(target_lang, target_lang),
            )

            # Dividir texto longo em chunks (limite de ~5000 chars por request)
            max_chunk_size = 4500

            if len(text) <= max_chunk_size:
                translated = translator.translate(text)
            else:
                # Dividir por parágrafos ou sentenças
                chunks = self._split_text(text, max_chunk_size)
                translated_chunks = []

                for chunk in chunks:
                    translated_chunk = translator.translate(chunk)
                    translated_chunks.append(translated_chunk)

                translated = ' '.join(translated_chunks)

            logger.info(f"Tradução concluída: {source_lang} -> {target_lang}")
            return translated

        except Exception as e:
            logger.error(f"Erro na tradução: {e}")
            return None

    def translate_segments(self, segments: List[Dict], source_lang: str = 'auto',
                           target_lang: str = 'en',
                           on_progress: Callable[[int, int], None] = lambda done, total: None) -> List[Dict]:
        """
        Traduz segmentos mantendo tempos e oradores.

        O texto transcrito fica em 'source_text'. Os tempos por palavra são retirados,
        porque não valem para o texto traduzido.

        Raises:
            Exception: se o serviço falhar. Nunca devolve uma mistura de idiomas.
        """
        if not self.available or not segments:
            return segments

        translator = self.translator(
            source=_GOOGLE_CODES.get(source_lang, source_lang),
            target=_GOOGLE_CODES.get(target_lang, target_lang),
        )
        texts = [' '.join(seg.get('text', '').split()) for seg in segments]
        translated: List[str] = []
        for batch in self._batches(texts):
            translated += self._translate_batch(translator, batch)
            on_progress(len(translated), len(texts))

        result = []
        for seg, source, text in zip(segments, texts, translated):
            new_seg = {k: v for k, v in seg.items() if k not in ('words', 'original_text', 'flags', 'reviewed')}
            result.append({**new_seg, 'text': text, 'source_text': source})
        logger.info(f"Traduzidos {len(result)} segmentos: {source_lang} -> {target_lang}")
        return result

    @staticmethod
    def _batches(texts: List[str], max_chars: int = 4500) -> List[List[str]]:
        """Agrupa frases para fazer uma requisição por bloco, não uma por frase"""
        batches: List[List[str]] = []
        size = 0
        for text in texts:
            if not batches or size + len(text) + 1 > max_chars:
                batches.append([])
                size = 0
            batches[-1].append(text)
            size += len(text) + 1
        return batches

    @staticmethod
    def _translate_batch(translator, batch: List[str]) -> List[str]:
        """Uma frase por linha, em um só pedido. Se as linhas não baterem, traduz uma a uma."""
        def request(text: str) -> str:
            try:
                return translator.translate(text) or ''
            except Exception as e:
                if type(e).__name__ == 'TooManyRequests':
                    raise RuntimeError(
                        "o Google Tradutor recusou o pedido por excesso de acessos a partir "
                        "desta rede. Tente mais tarde ou por outra conexão."
                    ) from e
                raise

        filled = [text for text in batch if text]
        lines = [line.strip() for line in request('\n'.join(filled)).split('\n')] if filled else []
        if len(lines) != len(filled) or not all(lines):
            lines = [request(text).strip() for text in filled]
        translated = iter(lines)
        return [next(translated) if text else '' for text in batch]

    def translate_result(self, result: Dict, target_lang: str = 'en',
                         on_progress: Callable[[int, int], None] = lambda done, total: None) -> Dict:
        """
        Traduz o resultado completo, frase por frase, preservando os tempos.

        Raises:
            RuntimeError: se a tradução falhar
        """
        if not self.available or not result:
            return result

        source_lang = result.get('translated_to') or result.get('language') or 'auto'
        translated = {**result, 'translated_to': target_lang}
        if result.get('segments'):
            translated['segments'] = self.translate_segments(
                result['segments'], source_lang, target_lang, on_progress
            )
            translated['text'] = plain_text(translated['segments'])
        else:
            text = self.translate_text(result.get('text', ''), source_lang, target_lang)
            if text is None:
                raise RuntimeError("o serviço de tradução não respondeu")
            translated['text'] = text
        return translated

    def _split_text(self, text: str, max_size: int) -> List[str]:
        """Divide texto em chunks respeitando limites"""
        chunks = []
        current_chunk = ""

        # Dividir por parágrafos primeiro
        paragraphs = text.split('\n\n')

        for para in paragraphs:
            if len(current_chunk) + len(para) + 2 <= max_size:
                current_chunk += para + '\n\n'
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())

                # Se parágrafo é maior que max_size, dividir por sentenças
                if len(para) > max_size:
                    sentences = para.replace('. ', '.|').split('|')
                    for sent in sentences:
                        if len(current_chunk) + len(sent) + 1 <= max_size:
                            current_chunk += sent + ' '
                        else:
                            if current_chunk:
                                chunks.append(current_chunk.strip())
                            current_chunk = sent + ' '
                else:
                    current_chunk = para + '\n\n'

        if current_chunk:
            chunks.append(current_chunk.strip())

        return chunks
