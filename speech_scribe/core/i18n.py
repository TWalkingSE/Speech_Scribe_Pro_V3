#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🌍 Internacionalização (i18n) - Speech Scribe Pro V3
Sistema de tradução da interface com dicionários pt/en/es
"""

from typing import Dict

from speech_scribe.utils.logger import logger

# Dicionários de tradução
TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "pt": {
        # Header
        "theme_dark": "🌙 Tema Escuro",
        "theme_light": "☀️ Tema Claro",

        # Tabs
        "tab_transcription": "🎙️ Transcrição",
        "tab_analysis": "🧠 Análise IA",
        "tab_settings": "⚙️ Configurações",
        "tab_batch": "📦 Lote",
        "tab_microphone": "🎤 Microfone",

        # Transcription config
        "preset": "Preset:",
        "model": "Modelo:",
        "language": "Idioma:",
        "speaker_recognition": "🎭 Reconhecimento de Oradores",
        "embed_subtitle": "🎬 Embutir Legenda no Vídeo",
        "start_transcription": "🎯 Iniciar Transcrição",
        "cancel": "⛔ Cancelar",
        "history": "📜 Histórico",
        "transcribing": "🔄 Transcrevendo...",
        "loading_model": "⏳ Carregando modelo...",

        # Actions
        "copy": "📋 Copiar",
        "save": "💾 Salvar",
        "export": "📤 Exportar",
        "search": "🔍 Buscar",
        "clear": "🗑️ Limpar",
        "translate": "🌐 Traduzir",
        "close": "Fechar",

        # Status
        "ready": "Pronto",
        "ready_to_transcribe": "Pronto para transcrever",
        "file_selected": "Arquivo selecionado:",
        "transcription_completed": "Concluído em",
        "transcription_cancelled": "Transcrição cancelada pelo usuário",
        "cancelling": "Cancelando transcrição...",
        "text_copied": "Texto copiado para área de transferência!",
        "no_text_to_copy": "Nenhum texto para copiar!",
        "no_file_selected": "Selecione um arquivo primeiro!",
        "file_not_found": "Arquivo não encontrado!",
        "select_file": "Selecionar Arquivo de Áudio/Vídeo",
        "file_saved": "Arquivo salvo:",
        "no_text_to_save": "Nenhum texto para salvar!",
        "confirm": "Confirmar",
        "clear_transcription_confirm": "Deseja limpar a transcrição atual?",
        "transcription_cleared": "Transcrição limpa",
        "settings_restored": "Configurações do usuário restauradas",
        "settings_saved": "Configurações do usuário salvas",

        # Analysis
        "analysis_options": "Opções de Análise",
        "sentiment_analysis": "Análise de Sentimento",
        "entity_extraction": "Extração de Entidades",
        "keywords": "Palavras-chave",
        "auto_summary": "Resumo Automático",
        "topic_identification": "Identificação de Tópicos",
        "analyze_transcription": "🧠 Analisar Transcrição",
        "chat_with_ai": "💬 Chat com IA",
        "analyzing": "Analisando transcrição com IA...",
        "no_transcription_for_analysis": "Faça uma transcrição primeiro!",
        "empty_transcription": "Texto da transcrição está vazio!",

        # Settings
        "hardware_settings": "Configurações de Hardware",
        "device": "Dispositivo:",
        "workers": "Workers:",
        "vram_usage": "Uso VRAM:",
        "gpu_info": "🎮 Informações da GPU",
        "optimize_gpu": "⚡ Otimizar GPU",
        "cache_settings": "Configurações de Cache",
        "clear_model_cache": "🗑️ Limpar Cache de Modelos",
        "clear_gpu_cache": "🧹 Limpar Cache GPU",
        "system_info": "Informações do Sistema",

        # Batch
        "files_in_queue": "📁 Arquivos na Fila",
        "add_files": "➕ Adicionar Arquivos",
        "add_folder": "📂 Adicionar Pasta",
        "remove_selected": "🗑️ Remover Selecionados",
        "clear_list": "🧹 Limpar Lista",
        "batch_settings": "⚙️ Configurações do Lote",
        "diarization": "Diarização",
        "progress": "📊 Progresso",
        "start_processing": "▶️ Iniciar Processamento",
        "cancel_processing": "⏹️ Cancelar",
        "export_all": "📤 Exportar Todos",
        "ready_to_process": "Pronto para processar",
        "processing": "Processando...",
        "drop_hint": "💡 Arraste arquivos ou pastas para cá",

        # Streaming
        "recording_settings": "🎤 Configurações de Gravação",
        "audio_device": "Dispositivo:",
        "start_recording": "🔴 Iniciar Gravação",
        "stop_and_transcribe": "⏹️ Parar e Transcrever",
        "ready_to_record": "Pronto para gravar",
        "recording": "Gravando... Fale no microfone",
        "processing_transcription": "Processando transcrição...",
        "transcription_done": "Transcrição concluída!",
        "use_transcription": "✅ Usar Transcrição",

        # Temporização, exportação e melhorias
        "options": "⚙️ Opções",
        "options_tip": "Mostra ou recolhe as configurações de transcrição",
        "view_mode": "Ver:",
        "mode_sentence": "Por frase",
        "mode_paragraph": "Parágrafo / orador",
        "mode_interval": "Por intervalo",
        "mode_word": "Palavra por palavra",
        "mode_plain": "Texto corrido",
        "follow_audio": "Acompanhar áudio",
        "follow_audio_tip": "Rola a tabela até a frase que está sendo ouvida",
        "inaudible_tip": "Marca as frases selecionadas, ou insere no texto que está sendo editado (Ctrl+I)",
        "rename_speaker": "Renomear orador",
        "rename_speaker_tip": "Troca o nome de um orador em toda a transcrição",
        "rename_which": "Qual orador?",
        "rename_to": "Novo nome para \"{name}\":",
        "result_placeholder": "O resultado da transcrição aparecerá aqui...",
        "col_time": "Tempo",
        "col_speaker": "Orador",
        "col_text": "Fala (duplo clique para corrigir)",
        "col_reviewed": "Conferido",
        "sentence_removed": "(frase removida)",
        "tip_original": "Texto original:",
        "tip_source": "Texto antes da tradução:",
        "tip_hallucination": "⚠️ Possível texto inventado pelo modelo. Confira no áudio.",
        "tip_confidence": "Confiança do reconhecimento:",
        "tip_doubtful_words": "Palavras duvidosas:",
        "summary": "{total} frases, {doubtful} a verificar, {reviewed} conferidas",
        "menu_restore": "Restaurar texto original",
        "menu_reviewed": "Marcar como conferido",
        "menu_inaudible": "Substituir por [inaudível]",
        "menu_remove": "Remover frase",
        "vocabulary": "Vocabulário:",
        "vocabulary_hint": "Nomes, siglas e termos do áudio, separados por vírgula",
        "num_speakers": "Número de oradores:",
        "num_speakers_auto": "automático",
        "subtitle_burned": "Fixa na imagem",
        "subtitle_track": "Faixa que liga e desliga",
        "subtitle_video": "🎬 Legendar Vídeo",
        "subtitle_video_tip": "Cria uma cópia do vídeo com a transcrição atual, já corrigida ou traduzida, como legenda",
        "subtitle_not_video": "O arquivo desta transcrição não é um vídeo, ou não foi encontrado.",
        "export_title": "Exportar Transcrição",
        "export_format": "Formato:",
        "export_times": "Incluir tempos",
        "export_layout": "Organizar:",
        "export_header": "Cabeçalho com dados do arquivo (nome, SHA-256, duração, modelo)",
        "export_doubts": "Destacar trechos a verificar",
        "export_stats": "Tempo de fala de cada orador",
        "export_choose_file": "Escolher onde salvar...",
        "translate_privacy": "O texto da transcrição será enviado ao Google Tradutor, pela internet. Não use com conteúdo sigiloso.\n\nDeseja continuar?",
        "dont_ask_again": "Não perguntar de novo",
        "playback_speed": "Velocidade de reprodução",
        "player_play_tip": "Tocar ou pausar (F8)",
        "player_back_tip": "Voltar 5 s (F7)",
        "player_forward_tip": "Avançar 5 s (F9)",
        "save_recording": "💾 Salvar Áudio",
        "save_recording_tip": "A gravação é apagada ao fechar o programa. Salve o áudio para guardá-lo.",
        "recording_kept": "A gravação foi mantida em:",
        "minutes_check": "Ata com tempos",
        "investigation_check": "🔎 Investigativa",
        "investigation_tip": "Pessoas, lugares, datas, valores, contatos, objetos e possíveis contradições,\nsempre com o minuto e o trecho da fala. Tudo é feito neste computador.",
        "diarization_failed": "A transcrição foi concluída, mas os oradores não foram identificados:",
        "batch_open_tip": "Duplo clique em um arquivo concluído abre a transcrição para conferir e corrigir",
        "audio_missing": "O áudio desta transcrição não foi encontrado:",

        # Errors
        "error": "Erro",
        "warning": "Aviso",
        "info": "Info",
        "success": "Sucesso",
    },

    "en": {
        # Header
        "theme_dark": "🌙 Dark Theme",
        "theme_light": "☀️ Light Theme",

        # Tabs
        "tab_transcription": "🎙️ Transcription",
        "tab_analysis": "🧠 AI Analysis",
        "tab_settings": "⚙️ Settings",
        "tab_batch": "📦 Batch",
        "tab_microphone": "🎤 Microphone",

        # Transcription config
        "preset": "Preset:",
        "model": "Model:",
        "language": "Language:",
        "speaker_recognition": "🎭 Speaker Recognition",
        "embed_subtitle": "🎬 Embed Subtitle in Video",
        "start_transcription": "🎯 Start Transcription",
        "cancel": "⛔ Cancel",
        "history": "📜 History",
        "transcribing": "🔄 Transcribing...",
        "loading_model": "⏳ Loading model...",

        # Actions
        "copy": "📋 Copy",
        "save": "💾 Save",
        "export": "📤 Export",
        "search": "🔍 Search",
        "clear": "🗑️ Clear",
        "translate": "🌐 Translate",
        "close": "Close",

        # Status
        "ready": "Ready",
        "ready_to_transcribe": "Ready to transcribe",
        "file_selected": "File selected:",
        "transcription_completed": "Completed in",
        "transcription_cancelled": "Transcription cancelled by user",
        "cancelling": "Cancelling transcription...",
        "text_copied": "Text copied to clipboard!",
        "no_text_to_copy": "No text to copy!",
        "no_file_selected": "Select a file first!",
        "file_not_found": "File not found!",
        "select_file": "Select Audio/Video File",
        "file_saved": "File saved:",
        "no_text_to_save": "No text to save!",
        "confirm": "Confirm",
        "clear_transcription_confirm": "Clear current transcription?",
        "transcription_cleared": "Transcription cleared",
        "settings_restored": "User settings restored",
        "settings_saved": "User settings saved",

        # Analysis
        "analysis_options": "Analysis Options",
        "sentiment_analysis": "Sentiment Analysis",
        "entity_extraction": "Entity Extraction",
        "keywords": "Keywords",
        "auto_summary": "Auto Summary",
        "topic_identification": "Topic Identification",
        "analyze_transcription": "🧠 Analyze Transcription",
        "chat_with_ai": "💬 Chat with AI",
        "analyzing": "Analyzing transcription with AI...",
        "no_transcription_for_analysis": "Transcribe first!",
        "empty_transcription": "Transcription text is empty!",

        # Settings
        "hardware_settings": "Hardware Settings",
        "device": "Device:",
        "workers": "Workers:",
        "vram_usage": "VRAM Usage:",
        "gpu_info": "🎮 GPU Information",
        "optimize_gpu": "⚡ Optimize GPU",
        "cache_settings": "Cache Settings",
        "clear_model_cache": "🗑️ Clear Model Cache",
        "clear_gpu_cache": "🧹 Clear GPU Cache",
        "system_info": "System Information",

        # Batch
        "files_in_queue": "📁 Files in Queue",
        "add_files": "➕ Add Files",
        "add_folder": "📂 Add Folder",
        "remove_selected": "🗑️ Remove Selected",
        "clear_list": "🧹 Clear List",
        "batch_settings": "⚙️ Batch Settings",
        "diarization": "Diarization",
        "progress": "📊 Progress",
        "start_processing": "▶️ Start Processing",
        "cancel_processing": "⏹️ Cancel",
        "export_all": "📤 Export All",
        "ready_to_process": "Ready to process",
        "processing": "Processing...",
        "drop_hint": "💡 Drag files or folders here",

        # Streaming
        "recording_settings": "🎤 Recording Settings",
        "audio_device": "Device:",
        "start_recording": "🔴 Start Recording",
        "stop_and_transcribe": "⏹️ Stop & Transcribe",
        "ready_to_record": "Ready to record",
        "recording": "Recording... Speak into the microphone",
        "processing_transcription": "Processing transcription...",
        "transcription_done": "Transcription complete!",
        "use_transcription": "✅ Use Transcription",

        # Temporização, exportação e melhorias
        "options": "⚙️ Options",
        "options_tip": "Shows or hides the transcription settings",
        "view_mode": "View:",
        "mode_sentence": "By sentence",
        "mode_paragraph": "Paragraph / speaker",
        "mode_interval": "By interval",
        "mode_word": "Word by word",
        "mode_plain": "Plain text",
        "follow_audio": "Follow audio",
        "follow_audio_tip": "Scrolls to the sentence being played",
        "inaudible_tip": "Marks the selected sentences, or inserts into the text being edited (Ctrl+I)",
        "rename_speaker": "Rename speaker",
        "rename_speaker_tip": "Changes a speaker name in the whole transcript",
        "rename_which": "Which speaker?",
        "rename_to": "New name for \"{name}\":",
        "result_placeholder": "The transcript will appear here...",
        "col_time": "Time",
        "col_speaker": "Speaker",
        "col_text": "Speech (double-click to correct)",
        "col_reviewed": "Reviewed",
        "sentence_removed": "(sentence removed)",
        "tip_original": "Original text:",
        "tip_source": "Text before translation:",
        "tip_hallucination": "⚠️ The model may have invented this text. Check the audio.",
        "tip_confidence": "Recognition confidence:",
        "tip_doubtful_words": "Doubtful words:",
        "summary": "{total} sentences, {doubtful} to check, {reviewed} reviewed",
        "menu_restore": "Restore original text",
        "menu_reviewed": "Mark as reviewed",
        "menu_inaudible": "Replace with [inaudível]",
        "menu_remove": "Remove sentence",
        "vocabulary": "Vocabulary:",
        "vocabulary_hint": "Names, acronyms and terms in the audio, separated by commas",
        "num_speakers": "Number of speakers:",
        "num_speakers_auto": "automatic",
        "subtitle_burned": "Burned into the image",
        "subtitle_track": "Track that can be turned off",
        "subtitle_video": "🎬 Subtitle Video",
        "subtitle_video_tip": "Creates a copy of the video with the current transcript, corrected or translated, as subtitles",
        "subtitle_not_video": "The file of this transcript is not a video, or was not found.",
        "export_title": "Export Transcript",
        "export_format": "Format:",
        "export_times": "Include times",
        "export_layout": "Layout:",
        "export_header": "Header with file data (name, SHA-256, duration, model)",
        "export_doubts": "Highlight passages to check",
        "export_stats": "Speaking time of each speaker",
        "export_choose_file": "Choose where to save...",
        "translate_privacy": "The transcript text will be sent to Google Translate over the internet. Do not use it with confidential content.\n\nContinue?",
        "dont_ask_again": "Do not ask again",
        "playback_speed": "Playback speed",
        "player_play_tip": "Play or pause (F8)",
        "player_back_tip": "Back 5 s (F7)",
        "player_forward_tip": "Forward 5 s (F9)",
        "save_recording": "💾 Save Audio",
        "save_recording_tip": "The recording is deleted when the program closes. Save the audio to keep it.",
        "recording_kept": "The recording was kept at:",
        "minutes_check": "Minutes with times",
        "investigation_check": "🔎 Investigative",
        "investigation_tip": "People, places, dates, amounts, contacts, objects and possible contradictions,\nalways with the time and the quoted speech. Everything runs on this computer.",
        "diarization_failed": "The transcription finished, but the speakers were not identified:",
        "batch_open_tip": "Double-click a finished file to open its transcript for review",
        "audio_missing": "The audio of this transcript was not found:",

        # Errors
        "error": "Error",
        "warning": "Warning",
        "info": "Info",
        "success": "Success",
    },

    "es": {
        # Header
        "theme_dark": "🌙 Tema Oscuro",
        "theme_light": "☀️ Tema Claro",

        # Tabs
        "tab_transcription": "🎙️ Transcripción",
        "tab_analysis": "🧠 Análisis IA",
        "tab_settings": "⚙️ Configuración",
        "tab_batch": "📦 Lote",
        "tab_microphone": "🎤 Micrófono",

        # Transcription config
        "preset": "Preset:",
        "model": "Modelo:",
        "language": "Idioma:",
        "speaker_recognition": "🎭 Reconocimiento de Hablantes",
        "embed_subtitle": "🎬 Incrustar Subtítulo en Video",
        "start_transcription": "🎯 Iniciar Transcripción",
        "cancel": "⛔ Cancelar",
        "history": "📜 Historial",
        "transcribing": "🔄 Transcribiendo...",
        "loading_model": "⏳ Cargando modelo...",

        # Actions
        "copy": "📋 Copiar",
        "save": "💾 Guardar",
        "export": "📤 Exportar",
        "search": "🔍 Buscar",
        "clear": "🗑️ Limpiar",
        "translate": "🌐 Traducir",
        "close": "Cerrar",

        # Status
        "ready": "Listo",
        "ready_to_transcribe": "Listo para transcribir",
        "file_selected": "Archivo seleccionado:",
        "transcription_completed": "Completado en",
        "transcription_cancelled": "Transcripción cancelada por el usuario",
        "cancelling": "Cancelando transcripción...",
        "text_copied": "¡Texto copiado al portapapeles!",
        "no_text_to_copy": "¡No hay texto para copiar!",
        "no_file_selected": "¡Seleccione un archivo primero!",
        "file_not_found": "¡Archivo no encontrado!",
        "select_file": "Seleccionar Archivo de Audio/Video",
        "file_saved": "Archivo guardado:",
        "no_text_to_save": "¡No hay texto para guardar!",
        "confirm": "Confirmar",
        "clear_transcription_confirm": "¿Desea limpiar la transcripción actual?",
        "transcription_cleared": "Transcripción limpiada",
        "settings_restored": "Configuraciones del usuario restauradas",
        "settings_saved": "Configuraciones del usuario guardadas",

        # Analysis
        "analysis_options": "Opciones de Análisis",
        "sentiment_analysis": "Análisis de Sentimiento",
        "entity_extraction": "Extracción de Entidades",
        "keywords": "Palabras clave",
        "auto_summary": "Resumen Automático",
        "topic_identification": "Identificación de Temas",
        "analyze_transcription": "🧠 Analizar Transcripción",
        "chat_with_ai": "💬 Chat con IA",
        "analyzing": "Analizando transcripción con IA...",
        "no_transcription_for_analysis": "¡Haga una transcripción primero!",
        "empty_transcription": "¡El texto de la transcripción está vacío!",

        # Settings
        "hardware_settings": "Configuración de Hardware",
        "device": "Dispositivo:",
        "workers": "Workers:",
        "vram_usage": "Uso VRAM:",
        "gpu_info": "🎮 Información de GPU",
        "optimize_gpu": "⚡ Optimizar GPU",
        "cache_settings": "Configuración de Caché",
        "clear_model_cache": "🗑️ Limpiar Caché de Modelos",
        "clear_gpu_cache": "🧹 Limpiar Caché GPU",
        "system_info": "Información del Sistema",

        # Batch
        "files_in_queue": "📁 Archivos en Cola",
        "add_files": "➕ Agregar Archivos",
        "add_folder": "📂 Agregar Carpeta",
        "remove_selected": "🗑️ Eliminar Seleccionados",
        "clear_list": "🧹 Limpiar Lista",
        "batch_settings": "⚙️ Configuración del Lote",
        "diarization": "Diarización",
        "progress": "📊 Progreso",
        "start_processing": "▶️ Iniciar Procesamiento",
        "cancel_processing": "⏹️ Cancelar",
        "export_all": "📤 Exportar Todos",
        "ready_to_process": "Listo para procesar",
        "processing": "Procesando...",
        "drop_hint": "💡 Arrastre archivos o carpetas aquí",

        # Streaming
        "recording_settings": "🎤 Configuración de Grabación",
        "audio_device": "Dispositivo:",
        "start_recording": "🔴 Iniciar Grabación",
        "stop_and_transcribe": "⏹️ Detener y Transcribir",
        "ready_to_record": "Listo para grabar",
        "recording": "Grabando... Hable al micrófono",
        "processing_transcription": "Procesando transcripción...",
        "transcription_done": "¡Transcripción completada!",
        "use_transcription": "✅ Usar Transcripción",

        # Temporização, exportação e melhorias
        "options": "⚙️ Opciones",
        "options_tip": "Muestra u oculta la configuración de transcripción",
        "view_mode": "Ver:",
        "mode_sentence": "Por frase",
        "mode_paragraph": "Párrafo / orador",
        "mode_interval": "Por intervalo",
        "mode_word": "Palabra por palabra",
        "mode_plain": "Texto corrido",
        "follow_audio": "Seguir audio",
        "follow_audio_tip": "Desplaza la tabla hasta la frase que se escucha",
        "inaudible_tip": "Marca las frases seleccionadas o inserta en el texto en edición (Ctrl+I)",
        "rename_speaker": "Renombrar orador",
        "rename_speaker_tip": "Cambia el nombre de un orador en toda la transcripción",
        "rename_which": "¿Qué orador?",
        "rename_to": "Nuevo nombre para \"{name}\":",
        "result_placeholder": "El resultado de la transcripción aparecerá aquí...",
        "col_time": "Tiempo",
        "col_speaker": "Orador",
        "col_text": "Texto (doble clic para corregir)",
        "col_reviewed": "Revisado",
        "sentence_removed": "(frase eliminada)",
        "tip_original": "Texto original:",
        "tip_source": "Texto antes de la traducción:",
        "tip_hallucination": "⚠️ Posible texto inventado por el modelo. Verifique el audio.",
        "tip_confidence": "Confianza del reconocimiento:",
        "tip_doubtful_words": "Palabras dudosas:",
        "summary": "{total} frases, {doubtful} por verificar, {reviewed} revisadas",
        "menu_restore": "Restaurar texto original",
        "menu_reviewed": "Marcar como revisado",
        "menu_inaudible": "Reemplazar por [inaudível]",
        "menu_remove": "Eliminar frase",
        "vocabulary": "Vocabulario:",
        "vocabulary_hint": "Nombres, siglas y términos del audio, separados por comas",
        "num_speakers": "Número de oradores:",
        "num_speakers_auto": "automático",
        "subtitle_burned": "Fija en la imagen",
        "subtitle_track": "Pista que se activa y desactiva",
        "subtitle_video": "🎬 Subtitular Video",
        "subtitle_video_tip": "Crea una copia del video con la transcripción actual, corregida o traducida, como subtítulo",
        "subtitle_not_video": "El archivo de esta transcripción no es un video o no se encontró.",
        "export_title": "Exportar Transcripción",
        "export_format": "Formato:",
        "export_times": "Incluir tiempos",
        "export_layout": "Organizar:",
        "export_header": "Encabezado con datos del archivo (nombre, SHA-256, duración, modelo)",
        "export_doubts": "Destacar fragmentos por verificar",
        "export_stats": "Tiempo de habla de cada orador",
        "export_choose_file": "Elegir dónde guardar...",
        "translate_privacy": "El texto de la transcripción se enviará a Google Traductor por internet. No lo use con contenido confidencial.\n\n¿Desea continuar?",
        "dont_ask_again": "No volver a preguntar",
        "playback_speed": "Velocidad de reproducción",
        "player_play_tip": "Reproducir o pausar (F8)",
        "player_back_tip": "Retroceder 5 s (F7)",
        "player_forward_tip": "Avanzar 5 s (F9)",
        "save_recording": "💾 Guardar Audio",
        "save_recording_tip": "La grabación se borra al cerrar el programa. Guarde el audio para conservarlo.",
        "recording_kept": "La grabación se conservó en:",
        "minutes_check": "Acta con tiempos",
        "investigation_check": "🔎 Investigativo",
        "investigation_tip": "Personas, lugares, fechas, valores, contactos, objetos y posibles contradicciones,\nsiempre con el minuto y la cita. Todo se hace en este equipo.",
        "diarization_failed": "La transcripción terminó, pero no se identificaron los oradores:",
        "batch_open_tip": "Doble clic en un archivo terminado abre la transcripción para revisarla",
        "audio_missing": "No se encontró el audio de esta transcripción:",

        # Errors
        "error": "Error",
        "warning": "Aviso",
        "info": "Info",
        "success": "Éxito",
    },
}


class I18n:
    """Gerenciador de internacionalização"""

    def __init__(self, lang: str = "pt"):
        self._lang = lang if lang in TRANSLATIONS else "pt"

    @property
    def lang(self) -> str:
        return self._lang

    def set_language(self, lang: str):
        """Define o idioma da interface"""
        if lang in TRANSLATIONS:
            self._lang = lang
            logger.info(f"Idioma da interface alterado para: {lang}")
        else:
            logger.warning(f"Idioma não suportado: {lang}")

    def t(self, key: str) -> str:
        """Retorna a tradução para a chave dada"""
        translations = TRANSLATIONS.get(self._lang, TRANSLATIONS["pt"])
        result = translations.get(key)
        if result is None:
            # Fallback para português
            result = TRANSLATIONS["pt"].get(key, key)
        return result


# Instância global
_i18n = None

def get_i18n(lang: str = "pt") -> I18n:
    """Retorna instância global de i18n"""
    global _i18n
    if _i18n is None:
        _i18n = I18n(lang)
    return _i18n
