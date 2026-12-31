#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🖥️ Interface de Linha de Comando - Speech Scribe Pro V3
CLI completa para transcrição e análise sem interface gráfica
"""

import argparse
import glob
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple


def _add_timing_arguments(parser: argparse.ArgumentParser):
    """Opções de temporização, iguais em transcribe e batch"""
    from speech_scribe.core.timed_text import DEFAULT_INTERVAL, MODE_SENTENCE, TIMED_MODES

    parser.add_argument('--timestamps', action='store_true',
                        help='Incluir o tempo de cada trecho (txt, docx e html)')
    parser.add_argument('--timestamp-mode', choices=TIMED_MODES, default=MODE_SENTENCE,
                        help=f'Como agrupar os tempos (padrão: {MODE_SENTENCE})')
    parser.add_argument('--interval', type=int, default=DEFAULT_INTERVAL,
                        help=f'Segundos por bloco em --timestamp-mode intervalo (padrão: {DEFAULT_INTERVAL})')
    parser.add_argument('--vocabulary', default='',
                        help='Nomes, siglas e termos do áudio, separados por vírgula')


def create_parser() -> argparse.ArgumentParser:
    """Cria parser de argumentos"""
    from speech_scribe.core.config import WHISPER_MODELS

    parser = argparse.ArgumentParser(
        prog='speech-scribe',
        description='🎙️ Speech Scribe Pro V3 - Transcrição de áudio/vídeo com IA',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  # Transcrever um arquivo
  speech-scribe transcribe audio.mp3
  
  # Transcrever com modelo específico
  speech-scribe transcribe audio.mp3 -m large-v3 -l pt
  
  # Transcrever múltiplos arquivos
  speech-scribe transcribe *.mp3 -o resultados/
  
  # Documento Word com o tempo de cada frase
  speech-scribe transcribe audio.mp3 -f docx --timestamps
  
  # Analisar transcrição existente
  speech-scribe analyze transcricao.txt --sentiment --keywords
  
  # Verificar status do sistema
  speech-scribe status
"""
    )

    parser.add_argument('--version', '-V', action='version', version='Speech Scribe Pro V3 3.0.0')
    parser.add_argument('--verbose', '-v', action='store_true', help='Modo verboso')
    parser.add_argument('--quiet', '-q', action='store_true', help='Modo silencioso')
    parser.add_argument('--json', action='store_true', help='Saída em formato JSON')

    subparsers = parser.add_subparsers(dest='command', help='Comandos disponíveis')

    # === Comando: transcribe ===
    transcribe_parser = subparsers.add_parser('transcribe', aliases=['t'],
                                               help='Transcrever arquivos de áudio/vídeo')
    transcribe_parser.add_argument('files', nargs='+', help='Arquivos para transcrever')
    transcribe_parser.add_argument('-m', '--model', default='small',
                                    choices=WHISPER_MODELS,
                                    help='Modelo Whisper (padrão: small)')
    transcribe_parser.add_argument('-l', '--language', default='auto',
                                    help='Idioma (auto, pt, en, es, etc.)')
    transcribe_parser.add_argument('-o', '--output', help='Diretório ou arquivo de saída')
    transcribe_parser.add_argument('-f', '--format', default='txt',
                                    choices=['txt', 'json', 'srt', 'vtt', 'docx', 'html', 'csv'],
                                    help='Formato de saída (padrão: txt)')
    transcribe_parser.add_argument('--diarize', action='store_true',
                                    help='Habilitar diarização (separação de oradores)')
    transcribe_parser.add_argument('--speakers', type=int,
                                    help='Número de oradores, se conhecido (com --diarize)')
    _add_timing_arguments(transcribe_parser)
    transcribe_parser.add_argument('--device', choices=['auto', 'cpu', 'cuda'],
                                    default='auto', help='Dispositivo para processamento')
    transcribe_parser.add_argument('--embed-subtitle', action='store_true',
                                    help='Embutir legenda no vídeo (requer FFmpeg)')
    transcribe_parser.add_argument('--burn-in', action=argparse.BooleanOptionalAction, default=True,
                                    help='Gravar a legenda na imagem. Com --no-burn-in, ela vira uma '
                                         'faixa que o player liga e desliga')
    transcribe_parser.add_argument('--keep-srt', action=argparse.BooleanOptionalAction, default=True,
                                    help='Manter arquivo SRT após embutir')

    # === Comando: analyze ===
    analyze_parser = subparsers.add_parser('analyze', aliases=['a'],
                                            help='Analisar texto transcrito')
    analyze_parser.add_argument('file', help='Arquivo de texto para analisar')
    analyze_parser.add_argument('--sentiment', action='store_true', help='Análise de sentimento')
    analyze_parser.add_argument('--keywords', action='store_true', help='Extração de palavras-chave')
    analyze_parser.add_argument('--entities', action='store_true', help='Extração de entidades')
    analyze_parser.add_argument('--summary', action='store_true', help='Gerar resumo')
    analyze_parser.add_argument('--topics', action='store_true', help='Identificar tópicos')
    analyze_parser.add_argument('--all', action='store_true', help='Todas as análises')
    analyze_parser.add_argument('--ollama', action='store_true', help='Usar Ollama para análise')
    analyze_parser.add_argument('--ollama-model', default='gpt-oss:20b', help='Modelo Ollama')
    analyze_parser.add_argument('-o', '--output', help='Arquivo de saída')

    # === Comando: batch ===
    batch_parser = subparsers.add_parser('batch', aliases=['b'],
                                          help='Processar múltiplos arquivos em batch')
    batch_parser.add_argument('files', nargs='+', help='Arquivos para processar')
    batch_parser.add_argument('-m', '--model', default='small', help='Modelo Whisper')
    batch_parser.add_argument('-l', '--language', default='auto', help='Idioma')
    batch_parser.add_argument('-o', '--output', help='Diretório de saída')
    batch_parser.add_argument('-w', '--workers', type=int, default=2,
                               help='Número de workers paralelos')
    _add_timing_arguments(batch_parser)
    batch_parser.add_argument('--analyze', action='store_true',
                               help='Analisar após transcrever')
    batch_parser.add_argument('--embed-subtitle', action='store_true',
                               help='Embutir legenda nos vídeos transcritos (requer FFmpeg)')

    # === Comando: status ===
    status_parser = subparsers.add_parser('status', aliases=['s'],
                                           help='Verificar status do sistema')
    status_parser.add_argument('--hardware', action='store_true', help='Mostrar info de hardware')
    status_parser.add_argument('--dependencies', action='store_true', help='Verificar dependências')
    status_parser.add_argument('--ollama', action='store_true', help='Verificar status do Ollama')
    status_parser.add_argument('--all', action='store_true', help='Mostrar tudo')

    return parser


def print_colored(text: str, color: str = 'white', bold: bool = False):
    """Imprime texto colorido"""
    colors = {
        'red': '\033[31m',
        'green': '\033[32m',
        'yellow': '\033[33m',
        'blue': '\033[34m',
        'magenta': '\033[35m',
        'cyan': '\033[36m',
        'white': '\033[37m',
    }
    reset = '\033[0m'
    bold_code = '\033[1m' if bold else ''

    color_code = colors.get(color, '')
    print(f"{bold_code}{color_code}{text}{reset}")


def print_header(text: str):
    """Imprime cabeçalho formatado"""
    print()
    print_colored(f"{'='*60}", 'cyan')
    print_colored(f"  {text}", 'cyan', bold=True)
    print_colored(f"{'='*60}", 'cyan')
    print()


def print_success(text: str):
    """Imprime mensagem de sucesso"""
    print_colored(f"✅ {text}", 'green')


def print_error(text: str):
    """Imprime mensagem de erro"""
    print_colored(f"❌ {text}", 'red')


def print_warning(text: str):
    """Imprime aviso"""
    print_colored(f"⚠️  {text}", 'yellow')


def print_info(text: str):
    """Imprime informação"""
    print_colored(f"ℹ️  {text}", 'blue')


def _expand_files(patterns: List[str]) -> List[Path]:
    """Expande curingas, que o terminal do Windows entrega sem expandir"""
    files: List[Path] = []
    for pattern in patterns:
        # Um nome real pode conter colchetes: só trata como curinga se não existir
        matches = [] if Path(pattern).exists() else sorted(glob.glob(pattern))
        files += [Path(match) for match in matches] or [Path(pattern)]
    return list(dict.fromkeys(files))


def _output_file(output: Optional[str], source: Path, extension: str, several: bool, used: set) -> Path:
    """
    Decide onde gravar. É pasta se já existir como pasta, se terminar em barra ou se
    houver vários arquivos; a pasta é criada quando necessário.
    """
    name = f"{source.stem}.{extension}"
    if not output:
        target = source.with_name(name)
    elif several or output.endswith(('/', '\\')) or Path(output).is_dir():
        Path(output).mkdir(parents=True, exist_ok=True)
        target = Path(output) / name
    else:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        return Path(output)

    # 'aula.mp3' e 'aula.wav' na mesma execução não podem gravar no mesmo arquivo
    base, n = target, 2
    while target in used:
        target = base.with_name(f"{base.stem} ({n}){base.suffix}")
        n += 1
    used.add(target)
    return target


def _create_engine(device: str, output_json: bool):
    from speech_scribe.core.config import AppConfig
    from speech_scribe.core.hardware import ModernHardwareDetector
    from speech_scribe.core.transcription import IntelligentTranscriptionEngine

    hardware = ModernHardwareDetector()
    if device == 'cuda' and not hardware.info['cuda_functional']:
        if not output_json:
            print_warning("CUDA solicitado, mas não está funcional. Usando CPU.")
    elif device != 'auto':
        hardware.optimizations['device'] = device
    return IntelligentTranscriptionEngine(AppConfig(), hardware)


def _transcribe_file(engine, path: Path, options, diarizer, output_json: bool) -> dict:
    """Transcreve um arquivo, mostrando o andamento quando há um terminal"""
    if not path.exists():
        raise FileNotFoundError("Arquivo não encontrado")
    show = not output_json and sys.stdout.isatty()
    result = engine.transcribe(
        str(path), options, diarizer=diarizer,
        on_progress=(lambda value: print(f"\r   {value}%  ", end='', flush=True)) if show else (lambda value: None),
    )
    if show:
        print('\r', end='')
    if not result.get('text'):
        raise ValueError("Nenhuma fala detectada no áudio")
    if result.get('diarization_error') and not output_json:
        print_warning(f"Oradores não identificados: {result['diarization_error']}")
    return result


def _embed_subtitle(path: Path, result: dict, burn_in: bool, keep_srt: bool, output_json: bool) -> Tuple[str, str]:
    """Legenda o vídeo, se for um. Retorna (arquivo gerado, erro)."""
    from speech_scribe.core.subtitle_embedder import embed_subtitle_from_transcription, is_video_file

    if not is_video_file(str(path)):
        return "", ""
    if not output_json:
        print_info(f"Embutindo legenda no vídeo: {path.name}")
    outcome = embed_subtitle_from_transcription(str(path), result, burn_in=burn_in, keep_srt=keep_srt)
    if not output_json:
        if outcome.success:
            print_success(f"Legenda embutida: {outcome.output_path}")
        else:
            print_error(f"Erro ao embutir legenda: {outcome.error}")
    return (outcome.output_path, "") if outcome.success else ("", outcome.error or "erro desconhecido")


def _can_embed(requested: bool, output_json: bool) -> bool:
    if not requested:
        return False
    from speech_scribe.core.subtitle_embedder import check_ffmpeg
    if check_ffmpeg():
        return True
    if not output_json:
        print_error("FFmpeg não encontrado. Instale o FFmpeg para embutir legendas.")
    return False


def cmd_transcribe(args, output_json: bool = False) -> int:
    """Comando de transcrição"""
    from speech_scribe.core.diarization import SpeakerDiarization
    from speech_scribe.core.exporters import get_export_manager
    from speech_scribe.core.transcription import TranscriptionOptions

    files = _expand_files(args.files)
    several = len(files) > 1
    if several and args.output and Path(args.output).suffix and not Path(args.output).is_dir():
        raise ValueError(f"há {len(files)} arquivos e -o indica um só ({args.output}). Informe uma pasta.")

    if not output_json:
        print_header("🎙️ Transcrição de Áudio/Vídeo")
    embed_subtitle = _can_embed(args.embed_subtitle, output_json)
    engine = _create_engine(args.device, output_json)

    diarizer = None
    if args.diarize:
        diarizer = SpeakerDiarization()
        if not diarizer.available:
            if not output_json:
                print_warning(f"Diarização indisponível: {diarizer.unavailable_reason}")
            diarizer = None

    if not output_json:
        print_info(f"Modelo: {args.model} | Idioma: {args.language} | Device: {engine.hardware.get_device_info()}")
        print()

    options = TranscriptionOptions(
        model=args.model, language=args.language, hotwords=args.vocabulary,
        diarize=diarizer is not None, num_speakers=args.speakers,
    )
    results = []
    used: set = set()

    for path in files:
        if not output_json:
            print_info(f"Processando: {path.name}")
        try:
            result = _transcribe_file(engine, path, options, diarizer, output_json)
            output_file = _output_file(args.output, path, args.format, several, used)

            if args.format == 'json':
                output_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            else:
                outcome = get_export_manager().export(
                    result, output_file, args.format,
                    include_timestamps=args.timestamps, mode=args.timestamp_mode, interval=args.interval,
                )
                if not outcome.success:
                    raise OSError(outcome.error)
                output_file = Path(outcome.output_path)

            entry = {
                'file': str(path),
                'output': str(output_file),
                'duration': result.get('processing_time', 0),
                'text_length': len(result['text']),
            }
            results.append(entry)
            if not output_json:
                print_success(f"Salvo: {output_file} ({result.get('processing_time', 0):.1f}s)")
            if result.get('diarization_error'):
                entry['diarization_error'] = result['diarization_error']

            if embed_subtitle:
                embedded, error = _embed_subtitle(path, result, args.burn_in, args.keep_srt, output_json)
                if embedded:
                    entry['subtitle_embedded'] = embedded
                elif error:
                    entry['subtitle_error'] = error

        except Exception as e:
            results.append({'file': str(path), 'error': str(e)})
            if not output_json:
                print_error(f"Erro: {path.name}: {e}")

    failed = sum('error' in entry for entry in results)
    if output_json:
        print(json.dumps({'transcriptions': results}, indent=2, ensure_ascii=False))
    else:
        print()
        print_info(f"Processamento concluído: {len(results) - failed} de {len(results)} arquivos")
    return 1 if failed else 0


def cmd_analyze(args, output_json: bool = False):
    """Comando de análise"""
    from speech_scribe.core.analysis import SmartAnalyzer

    if not output_json:
        print_header("🧠 Análise de Texto com IA")

    # Verificar arquivo
    path = Path(args.file)
    if not path.exists():
        if output_json:
            print(json.dumps({'error': 'Arquivo não encontrado'}))
        else:
            print_error(f"Arquivo não encontrado: {path}")
        return

    # Ler texto
    text = path.read_text(encoding='utf-8')

    if not output_json:
        print_info(f"Analisando: {path.name} ({len(text)} caracteres)")

    # Determinar análises
    analyses = []
    if args.all:
        analyses = ['sentiment', 'keywords', 'entities', 'summary', 'topics']
    else:
        if args.sentiment: analyses.append('sentiment')
        if args.keywords: analyses.append('keywords')
        if args.entities: analyses.append('entities')
        if args.summary: analyses.append('summary')
        if args.topics: analyses.append('topics')

    if not analyses:
        analyses = ['sentiment', 'keywords', 'summary']  # Padrão

    # Executar análise
    analyzer = SmartAnalyzer()
    results = analyzer.analyze_transcription(
        text,
        analyses,
        use_ollama=args.ollama,
        ollama_model=args.ollama_model if args.ollama else None,
    )
    serialized_results = json.dumps(results, indent=2, ensure_ascii=False)

    if args.output:
        output_path = Path(args.output)
        output_path.write_text(serialized_results, encoding='utf-8')

    # Saída
    if output_json:
        print(serialized_results)
    else:
        print()
        _print_analysis_results(results)

        # Salvar se solicitado
        if args.output:
            print_success(f"Resultados salvos: {output_path}")


def cmd_status(args, output_json: bool = False):
    """Comando de status"""
    from speech_scribe.core.dependencies import SmartDependencyManager
    from speech_scribe.core.hardware import ModernHardwareDetector

    status = {}

    if args.all or args.hardware or not any([args.hardware, args.dependencies, args.ollama]):
        hardware = ModernHardwareDetector()
        status['hardware'] = {
            'cpu_cores': hardware.info['cpu_count'],
            'memory_gb': hardware.info['memory_gb'],
            'cuda_available': hardware.info['cuda_available'],
            'cuda_functional': hardware.info['cuda_functional'],
            'device': hardware.optimizations['device'],
            'recommended_model': hardware.optimizations['recommended_model']
        }

        if hardware.info['cuda_functional']:
            gpu_info = hardware.get_detailed_gpu_info()
            status['hardware']['gpu'] = gpu_info['primary_gpu']

    if args.all or args.dependencies:
        dep_manager = SmartDependencyManager()
        missing = dep_manager.get_missing_dependencies()
        status['dependencies'] = {
            'all_installed': len(missing) == 0,
            'missing': missing
        }

    if args.all or args.ollama:
        try:
            import requests
            response = requests.get('http://127.0.0.1:11434/api/tags', timeout=5)
            if response.ok:
                models = response.json().get('models', [])
                status['ollama'] = {
                    'available': True,
                    'models': [m['name'] for m in models]
                }
            else:
                status['ollama'] = {'available': False}
        except Exception:
            status['ollama'] = {'available': False}

    if output_json:
        print(json.dumps(status, indent=2))
    else:
        print_header("📊 Status do Sistema")

        if 'hardware' in status:
            hw = status['hardware']
            print_colored("🖥️  Hardware:", 'cyan', bold=True)
            print(f"   CPU: {hw['cpu_cores']} cores")
            print(f"   RAM: {hw['memory_gb']:.1f} GB")

            if hw['cuda_functional']:
                print_colored(f"   GPU: ✅ {hw.get('gpu', {}).get('name', 'Disponível')}", 'green')
            elif hw['cuda_available']:
                print_colored("   GPU: ⚠️  CUDA detectado mas não funcional", 'yellow')
            else:
                print_colored("   GPU: ❌ Não disponível", 'red')

            print(f"   Device: {hw['device']}")
            print(f"   Modelo recomendado: {hw['recommended_model']}")
            print()

        if 'dependencies' in status:
            deps = status['dependencies']
            if deps['all_installed']:
                print_colored("📦 Dependências: ✅ Todas instaladas", 'green')
            else:
                print_colored(f"📦 Dependências: ❌ {len(deps['missing'])} ausentes", 'red')
                for dep in deps['missing']:
                    print(f"   - {dep}")
            print()

        if 'ollama' in status:
            ollama = status['ollama']
            if ollama['available']:
                print_colored(f"🤖 Ollama: ✅ Disponível ({len(ollama['models'])} modelos)", 'green')
            else:
                print_colored("🤖 Ollama: ❌ Não disponível", 'red')


def _print_analysis_results(results: dict):
    """Imprime resultados de análise formatados"""
    if 'sentiment' in results:
        print_colored("😊 Sentimento:", 'cyan', bold=True)
        s = results['sentiment']
        print(f"   Tipo: {s.get('sentiment', 'N/A')}")
        print(f"   Score: {s.get('score', 0):.2f}")
        print()

    if 'keywords' in results:
        print_colored("🔑 Palavras-chave:", 'cyan', bold=True)
        kw = results['keywords']
        for word, count in kw.get('top_keywords', [])[:10]:
            print(f"   • {word}: {count}")
        print()

    if 'summary' in results:
        print_colored("📄 Resumo:", 'cyan', bold=True)
        print(f"   {results['summary'].get('summary', 'N/A')}")
        print()

    if 'topics' in results:
        print_colored("🎯 Tópicos:", 'cyan', bold=True)
        t = results['topics']
        print(f"   Principal: {t.get('main_topic', 'N/A')}")
        print()


def cmd_batch(args, output_json: bool = False) -> int:
    """Comando de processamento em lote - salva tudo em um único arquivo"""
    from speech_scribe.core.timed_text import render
    from speech_scribe.core.transcription import TranscriptionOptions

    files = _expand_files(args.files)
    if not output_json:
        print_header("📦 Processamento em Lote")
    embed_subtitle = _can_embed(args.embed_subtitle, output_json)
    engine = _create_engine('auto', output_json)

    if not output_json:
        print_info(f"Modelo: {args.model} | Idioma: {args.language} | Device: {engine.hardware.get_device_info()}")
        print_info(f"Arquivos para processar: {len(files)}")
        print()

    options = TranscriptionOptions(model=args.model, language=args.language, hotwords=args.vocabulary)
    transcriptions = []  # [(path, text)]
    results_json = []

    for path in files:
        if not output_json:
            print_info(f"Processando: {path.name}")
        try:
            result = _transcribe_file(engine, path, options, None, output_json)
        except Exception as e:
            results_json.append({'file': str(path), 'error': str(e), 'status': 'failed'})
            if not output_json:
                print_error(f"Erro em {path.name}: {e}")
            continue

        text = result['text']
        if args.timestamps:
            text = render(result['segments'], args.timestamp_mode, args.interval)
        transcriptions.append((str(path), text))
        entry = {
            'file': str(path),
            'text_length': len(result['text']),
            'duration': result.get('processing_time', 0),
            'status': 'completed',
        }
        results_json.append(entry)
        if not output_json:
            print_success(f"Concluído: {path.name} ({result.get('processing_time', 0):.1f}s)")
        if embed_subtitle:
            _, error = _embed_subtitle(path, result, True, True, output_json)
            if error:
                entry['subtitle_error'] = error

    # Salvar transcrições em um único arquivo consolidado
    output_file = None
    if transcriptions:
        name = f"transcricoes_lote_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        if not args.output:
            output_file = Path(transcriptions[0][0]).parent / name
        elif args.output.endswith(('/', '\\')) or Path(args.output).is_dir():
            output_file = Path(args.output) / name
        else:
            output_file = Path(args.output)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        separator = "=" * 60
        output_file.write_text(
            "\n".join(f"Caminho: {path}\n\n{text.strip()}\n\n{separator}\n" for path, text in transcriptions),
            encoding='utf-8',
        )
        if not output_json:
            print()
            print_success(f"Transcrições salvas em arquivo único: {output_file}")

    # Resumo final
    errors = [entry for entry in results_json if entry['status'] == 'failed']
    if output_json:
        print(json.dumps({
            'batch_results': results_json,
            'summary': {
                'total': len(files),
                'completed': len(transcriptions),
                'errors': len(errors),
                'output_file': str(output_file) if output_file else None
            }
        }, indent=2, ensure_ascii=False))
    else:
        print()
        print_colored(f"{'='*40}", 'cyan')
        print_info(f"Total: {len(files)} | Sucesso: {len(transcriptions)} | Erros: {len(errors)}")
        for entry in errors:
            print_colored(f"   • {Path(entry['file']).name}: {entry['error']}", 'red')
    return 1 if errors else 0


def main():
    """Função principal da CLI"""
    # Redirecionado para arquivo, o Windows usaria cp1252 e falharia nos emojis
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')

    parser = create_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    output_json = args.json

    try:
        if args.command in ['transcribe', 't']:
            return cmd_transcribe(args, output_json)
        elif args.command in ['analyze', 'a']:
            cmd_analyze(args, output_json)
        elif args.command in ['status', 's']:
            cmd_status(args, output_json)
        elif args.command in ['batch', 'b']:
            return cmd_batch(args, output_json)
        else:
            parser.print_help()
            return 1

        return 0

    except KeyboardInterrupt:
        print_warning("\nOperação cancelada pelo usuário")
        return 130
    except Exception as e:
        if output_json:
            print(json.dumps({'error': str(e)}))
        else:
            print_error(f"Erro: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
