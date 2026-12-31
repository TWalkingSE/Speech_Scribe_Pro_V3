#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🎙️ Speech Scribe Pro V3 - Main Entry Point
Aplicativo de transcrição de áudio/vídeo com IA avançada
"""

import logging
import os
import sys

# Configurar encoding UTF-8 para Windows
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass

# Configurar logging antes de importar outros módulos
from speech_scribe.core.config import AppConfig
from speech_scribe.utils.logger import setup_logger

# Inicializar logger
config = AppConfig()
logger = setup_logger(config.log_dir)


def main():
    """Função principal da aplicação"""
    # Importar PyQt6 aqui para dar mensagem clara se não estiver disponível
    try:
        from PyQt6.QtWidgets import QApplication
    except ImportError:
        print("❌ PyQt6 não está disponível. Instale com: pip install PyQt6")
        logger.error("PyQt6 não está disponível")
        return 1

    from speech_scribe.core.dependencies import SmartDependencyManager
    from speech_scribe.gui.main_window import SpeechScribeProV3

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # Verificar dependências
    dep_manager = SmartDependencyManager()
    missing = dep_manager.get_missing_dependencies()

    if missing:
        print("⚠️  Dependências ausentes:")
        for dep in missing:
            print(f"   - {dep}")
        print("\n💡 Execute: pip install -r requirements.txt")

    # Iniciar aplicação
    logger.info("Speech Scribe Pro V3 iniciando...")
    window = SpeechScribeProV3()
    window.show()

    exit_code = app.exec()

    from speech_scribe.gui.threads import ThreadKeeper
    if ThreadKeeper.any_running():
        # Uma consulta à internet ou ao Ollama não pode ser interrompida. Sair normalmente
        # destruiria a thread ainda ativa e o Windows mostraria "parou de funcionar".
        logging.shutdown()
        os._exit(exit_code)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
