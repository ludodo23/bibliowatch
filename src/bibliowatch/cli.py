import argparse,sys
from importlib.util import find_spec
from pathlib import Path
from dotenv import load_dotenv
from .configuration import load_config, ConfigurationError
from .pipeline import run, resume_digests, sync_pdfs
from .budget import BudgetError
from .reanalysis import reanalyze
from .local_inventory import list_local_pdfs


def main():
    parser = argparse.ArgumentParser()
    commands = ['run', 'resume', 'sync-pdfs', 'dashboard', 'check-config', 'reanalyze', 'list-local']
    if find_spec('bibliowatch.documentary'):
        commands.append('extract')
    if find_spec('bibliowatch.comparison'):
        commands.append('compare-extractions')
    parser.add_argument('command', choices=commands)
    parser.add_argument('--root', default='.')
    parser.add_argument('--corpus', help='Manifeste JSON pour compare-extractions')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--extraction-profile', help='Profil de sélection des passages PDF')
    parser.add_argument('--paper-id', help='Identifiant du PDF local (commande reanalyze)')
    from .experiment_options import ANALYSIS_PROMPTS
    parser.add_argument('--analysis-prompt', choices=ANALYSIS_PROMPTS)
    parser.add_argument('--trace-passages', action='store_true')
    parser.add_argument('--output-dir', help='Dossier de sortie distinct pour la réanalyse')
    parser.add_argument('--limit', type=int, default=30, help='Nombre maximal de PDF à afficher dans list-local (30 par défaut)')
    parser.add_argument('--full-index', action='store_true', help='Exporter aussi l’index documentaire V4')
    args = parser.parse_args()
    if args.full_index and args.command != 'extract':
        parser.error('--full-index est réservé à extract')
    if args.extraction_profile and args.command == 'reanalyze' and not hasattr(args, 'trace_passages'):
        parser.error('Cette version limite les profils à extract')
    root = Path(args.root).resolve()
    if args.extraction_profile is not None and args.command not in ('extract', 'reanalyze'):
        parser.error('--extraction-profile est réservé à extract ou reanalyze')
    try:
        if args.command != 'reanalyze' and (args.analysis_prompt or args.trace_passages):
            parser.error('--analysis-prompt et --trace-passages sont réservés à reanalyze')
        # Toujours avant l'initialisation des clients LLM/Zotero, y compris pour le dashboard.
        cfg = load_config(root / 'config/settings.yaml')
    except ConfigurationError as exc:
        print(f'Configuration invalide : {exc}', file=sys.stderr)
        return 2
    if bool(args.corpus) != (args.command == 'compare-extractions'):
        parser.error('--corpus est obligatoire et réservé à compare-extractions')
    if args.command == 'compare-extractions':
        import json
        from .comparison import compare_extractions
        try:
            report = compare_extractions(root, root / args.corpus, cfg['max_text_chars'])
        except (ValueError, OSError, RuntimeError) as exc:
            print(f'Comparaison impossible : {exc}', file=sys.stderr)
            return 1
        print(json.dumps(report, indent=2))
        return int(any(profile['status'] != 'ok' for article in report['articles'].values()
                       for profile in article['profiles'].values()))
    if args.command == 'check-config':
        print(f'Configuration valide : {root / "config/settings.yaml"}')
        return 0
    if args.command == 'list-local':
        try:
            entries, orphans, absent = list_local_pdfs(root, args.limit)
        except (ValueError, FileNotFoundError) as exc:
            print(f'Inventaire impossible : {exc}', file=sys.stderr)
            return 1
        print(f'PDF locaux réanalysables affichés : {len(entries)} (limite : {args.limit})')
        for entry in entries:
            print(f"- {entry['id']} | {entry['title']} | DOI : {entry['doi'] or 'non disponible'}")
        if not entries:
            print('Aucun PDF avec métadonnées SQLite disponible pour reanalyze.')
        if absent:
            print(f'Articles SQLite sans PDF local : {absent}')
        if orphans:
            print(f'PDF locaux sans métadonnées SQLite : {len(orphans)} '
                  '(non réanalysables ; aucun téléchargement déclenché)')
        return 0
    if args.command == 'extract':
        from .documentary import extract_local
        if not args.paper_id:
            parser.error('extract requiert --paper-id')
        try:
            destination = extract_local(root, cfg, args.paper_id, args.output_dir,
                                        extraction_profile=args.extraction_profile or 'baseline',
                                        full_index=args.full_index)
        except (ValueError, FileNotFoundError) as exc:
            print(f'Extraction impossible : {exc}', file=sys.stderr)
            return 1
        print(f'Extraction enregistrée : {destination}')
        print('Aucun appel LLM')
        return 0
    load_dotenv(root / '.env')
    if args.command == 'reanalyze':
        if not args.paper_id:
            parser.error('reanalyze requiert --paper-id')
        try:
            options = {}
            if args.analysis_prompt:
                options['analysis_prompt'] = args.analysis_prompt
                print(f'Prompt scientifique : {args.analysis_prompt}', flush=True)
            if args.extraction_profile:
                options['extraction_profile'] = args.extraction_profile
                print(f'Profil extraction : {args.extraction_profile}', flush=True)
            if args.trace_passages:
                options['trace_passages'] = True
            destination, usage = reanalyze(root, cfg, args.paper_id, args.output_dir, **options)
        except (ValueError, FileNotFoundError, BudgetError) as exc:
            print(f'Réanalyse impossible : {exc}', file=sys.stderr)
            return 1
        print(f'Réanalyse enregistrée : {destination}', flush=True)
        print(f"LLM tokens locaux : entrée={usage['prompt_tokens']}, "
              f"sortie={usage['completion_tokens']}, total={usage['total_tokens']}", flush=True)
        return 0
    if args.command == 'dashboard':
        import subprocess
        return subprocess.call([
            sys.executable, '-m', 'streamlit', 'run',
            str(Path(__file__).with_name('dashboard.py')),
            '--server.address=127.0.0.1', '--', str(root),
        ])
    if args.command == 'resume':
        return 0 if resume_digests(root, cfg) == 'success' else 1
    if args.command == 'sync-pdfs':
        return 0 if sync_pdfs(root, cfg) == 'success' else 1
    return 0 if run(root, cfg, args.dry_run) in ('success', 'dry-run') else 1


if __name__ == '__main__':
    raise SystemExit(main())
