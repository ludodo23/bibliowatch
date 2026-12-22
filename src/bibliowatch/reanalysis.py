"""Réanalyser un PDF local connu, sans discovery, scoring ni écriture Zotero."""
import json
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from .core import connect, write_note
from .documentary import EXTRACTORS
from .scientific import (
    ANALYSIS_PROMPTS, source_passages, verified_analysis, render_article,
)
from .services import LLM


def analysis_payload(title, basis, excerpts):
    return {
        'title': title,
        'basis': basis,
        'passages': [{'id': p['id'], 'texte': p['texte']} for p in excerpts],
        'partial_source': True,
    }


def reanalyze(root, cfg, paper_id, output_dir=None, *, extraction_profile='baseline',
              trace_passages=False, analysis_prompt='baseline'):
    """Un appel LLM maximum. La base, les notes originales et Zotero restent intacts."""
    if analysis_prompt not in ANALYSIS_PROMPTS:
        raise ValueError('Variante de prompt inconnue')
    root = Path(root)
    if not re.fullmatch(r'[0-9a-f]{24}', paper_id):
        raise ValueError('paper-id invalide : identifiant hexadécimal de 24 caractères attendu')
    path = root / 'data' / 'pdf' / (paper_id + '.pdf')
    if not path.is_file():
        raise FileNotFoundError(f'PDF local absent pour {paper_id} ; aucune recherche déclenchée')

    # Le PDF est lu avant de créer le client LLM ; en cas d'erreur, zéro appel.
    if extraction_profile not in EXTRACTORS:
        raise ValueError('Profil extraction inconnu')
    extractor = EXTRACTORS[extraction_profile]
    text, basis = extractor(path, cfg['max_text_chars'])
    with connect(root / 'data' / 'watch.db') as db:
        item = db.execute(
            'SELECT payload,zotero_key FROM papers WHERE id=?', (paper_id,)
        ).fetchone()
    if not item:
        raise ValueError('Article absent de SQLite ; aucune recherche déclenchée')
    metadata = json.loads(item['payload'])
    title = metadata.get('title', '')
    excerpts = source_passages(text)
    if trace_passages:
        folder = Path(output_dir) if output_dir else Path('output/recette-reanalyse')
        if not folder.is_absolute():
            folder = root / folder
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
        trace = dict(profile=extraction_profile, analysis_prompt=analysis_prompt, paper_id=paper_id,
                     max_text_chars=cfg['max_text_chars'], selected_chars=len(text),
                     sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),
                     basis=basis, passages=excerpts)
        (folder / f'{paper_id}-{stamp}-passages.json').write_text(
            json.dumps(trace, ensure_ascii=False, indent=2), encoding='utf-8')
    llm = LLM(cfg['max_llm_calls_per_run'])
    if cfg.get('llm'):
        llm.configure(cfg['llm'])
    raw = llm.ask(
        ANALYSIS_PROMPTS[analysis_prompt],
        analysis_payload(title, basis, excerpts),
    )
    verified = verified_analysis(raw, text, passages=excerpts)
    md = render_article(
        title, metadata.get('doi', ''), item['zotero_key'] or 'non-renseigne',
        basis, verified,
    )
    folder = Path(output_dir) if output_dir else Path('output/recette-reanalyse')
    if not folder.is_absolute():
        folder = root / folder
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    name = f'BW Article {paper_id} - reanalyse-{stamp}'
    destination = write_note(folder, name, md)
    return destination, llm.usage
