import importlib.util
import os
from typing import Any, Callable, Dict, List, Optional

from speech_scribe.core.audio_io import SAMPLE_RATE, load_audio
from speech_scribe.core.exceptions import (
    DiarizationNotAvailableError,
    DiarizationProcessError,
    TranscriptionCancelled,
)
from speech_scribe.utils.logger import logger

# O primeiro é o modelo atual do pyannote 4; o segundo atende quem só aceitou os termos antigos.
PIPELINES = (
    "pyannote/speaker-diarization-community-1",
    "pyannote/speaker-diarization-3.1",
)

# Distância máxima para atribuir a palavra ao turno vizinho quando não há sobreposição.
_NEAREST_TURN_SECONDS = 0.5


class SpeakerDiarization:
    """Diarização (separação de vozes) usando pyannote.audio 4"""

    def __init__(self):
        self.pipeline = None
        self.hf_token = os.environ.get("HUGGINGFACE_TOKEN")
        self.torch_available = False
        self.unavailable_reason = ""

        try:
            import torch
            self.torch_available = True
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            self.device = "cpu"
            logger.warning("PyTorch não disponível ou com erro de DLL - diarização usará CPU")

        self.available = self._check_availability()
        logger.info(f"Diarização inicializada: disponível={self.available}, device={self.device}")

    def _check_availability(self) -> bool:
        """Verifica pacote e token sem importar o pyannote, que é lento para carregar"""
        try:
            installed = importlib.util.find_spec("pyannote.audio") is not None
        except (ImportError, ValueError):
            installed = False

        if not installed:
            self.unavailable_reason = "pyannote.audio não instalado"
        elif not self.torch_available:
            self.unavailable_reason = "PyTorch não disponível"
        elif not self.hf_token:
            self.unavailable_reason = "HUGGINGFACE_TOKEN ausente no .env"
        else:
            return True

        logger.warning(f"Diarização indisponível: {self.unavailable_reason}")
        return False

    def _load_pipeline(self):
        """Carrega o pipeline. Levanta DiarizationNotAvailableError com o motivo."""
        if self.pipeline is not None:
            return self.pipeline

        import torch
        from pyannote.audio import Pipeline

        errors = []
        for name in PIPELINES:
            try:
                logger.info(f"Carregando modelo de diarização {name}...")
                pipeline = Pipeline.from_pretrained(name, token=self.hf_token)
            except Exception as e:
                errors.append(e)
                logger.warning(f"{name}: {e}")
                continue
            if pipeline is None:
                errors.append(PermissionError(name))
                continue

            if self.device == "cuda":
                try:
                    pipeline.to(torch.device("cuda"))
                except Exception as e:
                    logger.warning(f"Diarização ficará na CPU: {e}")
                    self.device = "cpu"
            self.pipeline = pipeline
            return pipeline

        raise DiarizationNotAvailableError(self._token_problem() or self._explain(errors))

    def _token_problem(self) -> str:
        """
        Pergunta ao Hugging Face se o token vale e se pode ler modelos com termos de uso.

        Nos dois casos o pyannote mostra a mesma mensagem de quem não aceitou os termos, e
        aceitar os termos de novo não resolveria.
        """
        try:
            from huggingface_hub import HfApi
            info = HfApi().whoami(token=self.hf_token)
        except Exception as e:
            if getattr(getattr(e, 'response', None), 'status_code', None) == 401:
                return (
                    "o token do Hugging Face venceu ou é inválido. Crie outro em "
                    "https://huggingface.co/settings/tokens, troque o HUGGINGFACE_TOKEN no "
                    "arquivo .env e abra o programa de novo"
                )
            return ""

        token = ((info or {}).get('auth') or {}).get('accessToken') or {}
        if token.get('role') == 'fineGrained' and not (token.get('fineGrained') or {}).get('canReadGatedRepos'):
            return (
                "o token do Hugging Face não tem permissão para ler modelos com termos de uso. Em "
                "https://huggingface.co/settings/tokens, edite o token e marque \"Read access to contents of "
                "all public gated repos you can access\", ou crie um token do tipo Read. Aceite também os "
                f"termos em https://huggingface.co/{PIPELINES[0]}"
            )
        return ""

    @staticmethod
    def _explain(errors: List[Exception]) -> str:
        """Transforma o erro do Hugging Face em uma instrução que o usuário pode seguir"""
        text = " ".join(f"{type(e).__name__} {e}" for e in errors).lower()
        if any(term in text for term in ("gated", "403", "401", "permission", "restricted", "awaiting")):
            return (
                "o Hugging Face recusou o acesso ao modelo. Entre com a conta do seu token, "
                f"aceite os termos em https://huggingface.co/{PIPELINES[0]} e tente de novo"
            )
        return str(errors[-1]) if errors else "motivo desconhecido"

    def process_diarization(
        self,
        audio_path: str,
        audio=None,
        num_speakers: Optional[int] = None,
        is_cancelled: Callable[[], bool] = lambda: False,
    ) -> List[Dict[str, Any]]:
        """
        Retorna os turnos de fala: [{'start', 'end', 'speaker', 'duration'}].

        Args:
            audio: Amostras mono a 16 kHz já decodificadas (opcional)
            num_speakers: Número de pessoas, se conhecido

        Raises:
            DiarizationNotAvailableError, DiarizationProcessError, TranscriptionCancelled
        """
        if not self.available:
            raise DiarizationNotAvailableError(self.unavailable_reason)

        import torch

        pipeline = self._load_pipeline()
        if audio is None:
            audio = load_audio(audio_path)
        # Em memória: dispensa o torchcodec, que exige DLLs do FFmpeg
        source = {'waveform': torch.from_numpy(audio).unsqueeze(0), 'sample_rate': SAMPLE_RATE}

        def hook(*_args, **_kwargs):
            if is_cancelled():
                raise TranscriptionCancelled()

        kwargs = {'hook': hook}
        if num_speakers:
            kwargs['num_speakers'] = num_speakers

        try:
            try:
                output = pipeline(source, **kwargs)
            except TranscriptionCancelled:
                raise
            except Exception as e:
                if self.device != "cuda" or "cuda" not in str(e).lower():
                    raise
                logger.warning(f"Erro de GPU na diarização, tentando CPU: {e}")
                torch.cuda.empty_cache()
                self.device = "cpu"
                output = pipeline.to(torch.device("cpu"))(source, **kwargs)
        except TranscriptionCancelled:
            raise
        except Exception as e:
            raise DiarizationProcessError(audio_path, str(e)) from e

        # pyannote 4: versão sem sobreposição, feita para combinar com transcrição
        annotation = getattr(output, 'exclusive_speaker_diarization', output)
        turns = [
            {'start': float(turn.start), 'end': float(turn.end), 'speaker': label,
             'duration': float(turn.end - turn.start)}
            for turn, _, label in annotation.itertracks(yield_label=True)
        ]
        turns.sort(key=lambda t: t['start'])
        self._name_speakers(turns)

        logger.info(f"Diarização concluída: {len(turns)} turnos, {len({t['speaker'] for t in turns})} oradores")
        return turns

    @staticmethod
    def _name_speakers(turns: List[dict]):
        """Troca SPEAKER_00 por 'Orador 1', na ordem em que cada um fala pela primeira vez"""
        names: Dict[str, str] = {}
        for turn in turns:
            label = turn['speaker']
            turn['speaker'] = names.setdefault(label, f"Orador {len(names) + 1}")

    def merge_with_transcription(self, transcription_segments: List[Dict],
                                 speaker_segments: List[Dict]) -> List[Dict]:
        """
        Atribui um orador a cada palavra (ou ao segmento, se não houver palavras).

        Sem voz detectada no trecho, o orador fica vazio: não se atribui fala a alguém
        sem indício.
        """
        if not speaker_segments:
            return transcription_segments

        merged = []
        for segment in transcription_segments:
            segment = dict(segment)
            words = segment.get('words') or []
            if words:
                words = [
                    {**w, 'speaker': self._find_speaker_for_segment(w['start'], w['end'], speaker_segments)}
                    for w in words
                ]
                self._smooth(words)
                segment['words'] = words

            start, end = segment.get('start', 0), segment.get('end', segment.get('start', 0))
            speaker = self._find_speaker_for_segment(start, end, speaker_segments)
            segment['speaker'] = speaker
            segment['speaker_confidence'] = self._calculate_speaker_confidence(
                start, end, speaker, speaker_segments
            )
            merged.append(segment)
        return merged

    @staticmethod
    def _smooth(words: List[dict]):
        """Uma palavra isolada entre duas do mesmo orador é imprecisão de fronteira"""
        for before, word, after in zip(words, words[1:], words[2:]):
            if before['speaker'] == after['speaker'] != word['speaker']:
                word['speaker'] = before['speaker']

    def _find_speaker_for_segment(self, start: float, end: float,
                                  speaker_segments: List[Dict]) -> str:
        """Orador com maior sobreposição; senão, o turno vizinho muito próximo; senão, vazio"""
        overlaps: Dict[str, float] = {}
        nearest, nearest_distance = "", _NEAREST_TURN_SECONDS

        for turn in speaker_segments:
            overlap = min(end, turn['end']) - max(start, turn['start'])
            if overlap > 0:
                overlaps[turn['speaker']] = overlaps.get(turn['speaker'], 0) + overlap
            elif -overlap <= nearest_distance:
                nearest, nearest_distance = turn['speaker'], -overlap

        return max(overlaps, key=overlaps.get) if overlaps else nearest

    def _calculate_speaker_confidence(self, start: float, end: float,
                                      speaker: str, speaker_segments: List[Dict]) -> float:
        """Fração do trecho coberta pelos turnos do orador"""
        if end <= start:
            return 0.0
        covered = sum(
            max(0.0, min(end, t['end']) - max(start, t['start']))
            for t in speaker_segments if t['speaker'] == speaker
        )
        return min(1.0, covered / (end - start))

    def get_speaker_statistics(self, segments: List[Dict]) -> Dict[str, Any]:
        """Estatísticas por orador, na ordem de aparição"""
        groups: Dict[str, List[Dict]] = {}
        for segment in segments:
            groups.setdefault(segment.get('speaker') or 'Não identificado', []).append(segment)

        stats = {}
        for speaker, items in groups.items():
            duration = sum(s.get('end', 0) - s.get('start', 0) for s in items)
            words = sum(len(s.get('text', '').split()) for s in items)
            stats[speaker] = {
                'segments_count': len(items),
                'total_duration': duration,
                'total_words': words,
                'avg_segment_duration': duration / len(items),
                'words_per_minute': words / duration * 60 if duration > 0 else 0,
            }
        return stats
