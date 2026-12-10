import argparse,sys
from pathlib import Path
from dotenv import load_dotenv
from .configuration import load_config, ConfigurationError
from .pipeline import run, resume_digests, sync_pdfs
from .reanalysis import reanalyze
from .local_inventory import list_local_pdfs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['run', 'resume', 'sync-pdfs', 'dashboard', 'check-config', 'reanalyze', 'list-local'])
    parser.add_argument('--root', default='.')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--paper-id', help='Identifiant du PDF local (commande reanalyze)')
    parser.add_argument('--output-dir', help='Dossier de sortie distinct pour la réanalyse')
    parser.add_argument('--limit', type=int, default=30, help='Nombre maximal de PDF à afficher dans list-local (30 par défaut)')
    parser.add_argument('--analysis-prompt', choices=['baseline', 'bw006'],
                        default=None, help='Variante expérimentale (reanalyze uniquement)')
    args = parser.parse_args()
    if args.analysis_prompt is not None and args.command != 'reanalyze':
        parser.error('--analysis-prompt est réservé à reanalyze')
    root = Path(args.root).resolve()
    try:
        # Toujours avant l'initialisation des clients LLM/Zotero, y compris pour le dashboard.
        cfg = load_config(root / 'config/settings.yaml')
    except ConfigurationError as exc:
        print(f'Configuration invalide : {exc}', file=sys.stderr)
        return 2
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
    load_dotenv(root / '.env')
    if args.command == 'reanalyze':
        if not args.paper_id:
            parser.error('reanalyze requiert --paper-id')
        try:
            if args.analysis_prompt is None:
                destination, usage = reanalyze(root, cfg, args.paper_id, args.output_dir)
            else:
                print(f'Prompt scientifique : {args.analysis_prompt}', flush=True)
                destination, usage = reanalyze(root, cfg, args.paper_id, args.output_dir,
                                               analysis_prompt=args.analysis_prompt)
        except (ValueError, FileNotFoundError) as exc:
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
