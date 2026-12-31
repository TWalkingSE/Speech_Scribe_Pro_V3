#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🎚️ Presets de Qualidade - Speech Scribe Pro V3
Perfis pré-configurados para diferentes cenários de uso
"""

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional


class PresetType(Enum):
    """Tipos de preset disponíveis"""
    RAPIDO = "rapido"
    BALANCEADO = "balanceado"
    MAXIMA_QUALIDADE = "maxima_qualidade"
    PODCAST = "podcast"
    REUNIAO = "reuniao"
    ENTREVISTA = "entrevista"
    PALESTRA = "palestra"
    DEGRAVACAO = "degravacao"
    INTERROGATORIO = "interrogatorio"
    ESCUTA = "escuta"
    WHATSAPP = "whatsapp"


@dataclass
class QualityPreset:
    """Configurações de um preset de qualidade"""
    name: str
    description: str
    preset_type: PresetType
    model: str = "small"
    language: str = "auto"
    beam_size: int = 5
    best_of: int = 5
    temperature: float = 0.0
    vad_filter: bool = True
    vad_threshold: float = 0.5  # menor = descarta menos fala baixa
    diarize: Optional[bool] = None  # None = mantém a escolha do usuário


# Presets padrão
PRESETS: Dict[PresetType, QualityPreset] = {
    PresetType.RAPIDO: QualityPreset(
        name="⚡ Rápido",
        description="Transcrição rápida, qualidade básica",
        preset_type=PresetType.RAPIDO,
        model="tiny",
        beam_size=1,
        best_of=1,
        vad_filter=True
    ),
    PresetType.BALANCEADO: QualityPreset(
        name="⚖️ Balanceado",
        description="Equilíbrio entre velocidade e qualidade",
        preset_type=PresetType.BALANCEADO,
        model="small",
        beam_size=5,
        best_of=5,
        vad_filter=True
    ),
    PresetType.MAXIMA_QUALIDADE: QualityPreset(
        name="🎯 Máxima Qualidade",
        description="Melhor precisão, mais lento",
        preset_type=PresetType.MAXIMA_QUALIDADE,
        model="large-v3",
        beam_size=10,
        best_of=10
    ),
    PresetType.PODCAST: QualityPreset(
        name="🎙️ Podcast",
        description="Otimizado para podcasts e entrevistas",
        preset_type=PresetType.PODCAST,
        model="medium",
        beam_size=8,
        best_of=5,
        vad_filter=True
    ),
    PresetType.REUNIAO: QualityPreset(
        name="👥 Reunião",
        description="Otimizado para reuniões com múltiplos falantes",
        preset_type=PresetType.REUNIAO,
        model="medium",
        beam_size=8,
        best_of=8,
        vad_filter=True
    ),
    PresetType.ENTREVISTA: QualityPreset(
        name="🎤 Entrevista",
        description="Alta qualidade para entrevistas",
        preset_type=PresetType.ENTREVISTA,
        model="large-v2",
        beam_size=8,
        best_of=5,
        vad_filter=True
    ),
    PresetType.PALESTRA: QualityPreset(
        name="🎓 Palestra",
        description="Otimizado para palestras e aulas",
        preset_type=PresetType.PALESTRA,
        model="medium",
        beam_size=5,
        best_of=5,
        vad_filter=True
    ),
    PresetType.DEGRAVACAO: QualityPreset(
        name="📄 Degravação",
        description="Mais sensível a fala baixa e distante. Confira os trechos destacados.",
        preset_type=PresetType.DEGRAVACAO,
        model="large-v3",
        beam_size=10,
        best_of=10,
        vad_filter=True,
        vad_threshold=0.3
    ),
    # Investigação. Não há vocabulário policial embutido: ele induziria o modelo a escrever
    # termos que ninguém disse.
    PresetType.INTERROGATORIO: QualityPreset(
        name="🚔 Interrogatório / Oitiva",
        description="Separa os oradores. Serve também para ligações telefônicas. "
                    "Informe o número de pessoas, se souber.",
        preset_type=PresetType.INTERROGATORIO,
        model="large-v3",
        language="pt",
        beam_size=10,
        best_of=10,
        vad_threshold=0.3,
        diarize=True
    ),
    PresetType.ESCUTA: QualityPreset(
        name="🕵️ Escuta / Câmera",
        description="Para fala distante ou com ruído. Informe o número de pessoas: sem isso, "
                    "as vozes podem virar uma só. Confira tudo com o áudio.",
        preset_type=PresetType.ESCUTA,
        model="large-v3",
        language="pt",
        beam_size=10,
        best_of=10,
        # Medido com fala distante simulada: 0.5 perdeu 38% das palavras, 0.3 21% e 0.2 16%
        vad_threshold=0.2,
        diarize=True
    ),
    PresetType.WHATSAPP: QualityPreset(
        name="💬 Áudio de WhatsApp",
        description="Rápido, para muitos áudios de uma pessoa só. Não separa oradores.",
        preset_type=PresetType.WHATSAPP,
        model="large-v3-turbo",
        language="pt",
        vad_threshold=0.3,
        diarize=False
    ),
}


class PresetManager:
    """Gerenciador de presets"""

    def __init__(self):
        self._presets = PRESETS.copy()

    def get_preset(self, preset_type: PresetType) -> QualityPreset:
        """Obtém um preset pelo tipo"""
        return self._presets.get(preset_type, PRESETS[PresetType.BALANCEADO])

    def get_preset_names(self) -> List[str]:
        """Retorna nomes dos presets para UI"""
        return [p.name for p in self._presets.values()]

    def get_by_name(self, name: str) -> Optional[QualityPreset]:
        """Obtém preset pelo nome"""
        for preset in self._presets.values():
            if preset.name == name:
                return preset
        return None


_manager: Optional[PresetManager] = None


def get_preset_manager() -> PresetManager:
    """Obtém gerenciador de presets singleton"""
    global _manager
    if _manager is None:
        _manager = PresetManager()
    return _manager


__all__ = ['PresetType', 'QualityPreset', 'PRESETS', 'PresetManager', 'get_preset_manager']
