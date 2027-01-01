from pathlib import Path
from datetime import date,timedelta
from dataclasses import asdict
import json,re,traceback,os,hashlib
from filelock import FileLock
from .core import connect,now,dedup,write_note
from .sources import SOURCES
from .provenance import methods, snapshot
from .budget import BudgetError
from .services import LLM,Zotero,fetch_pdf,ZoteroWriteError,LLMQuotaError
from .scientific import (ANALYSIS_INSTRUCTION, DIGEST_INSTRUCTION, source_passages, verified_analysis,
                         render_article, parse_digest, render_digest)

def compact_digest_notes(notes, max_chars=12000):
    """Limiter la taille par fiche en conservant titre et identifiant."""
    budget = max(250, (max_chars - 1500) // max(1, len(notes)))
    return [
        {**note, 'analysis': str(note.get('analysis', ''))[:budget]}
        for note in notes
    ]


def _write_digest(db, root, cfg, llm, run_id, topic_id, topic_name, notes):
    """La tâche demeure dans SQLite si l'appel LLM ou l'écriture échoue."""
    llm.profile = next((t.get('profile_context') for t in cfg['topics'] if t['id'] == topic_id), None)
    structured = parse_digest(
        llm.ask(DIGEST_INSTRUCTION, compact_digest_notes(notes)), notes
    ) if len(notes) > 1 else None
    digest = render_digest(topic_name, notes, structured)
    started = db.execute('SELECT substr(started,1,10) FROM runs WHERE id=?', (run_id,)).fetchone()[0]
    week = date.fromisoformat(started).isocalendar()
    name = f"BW {week.year}-W{week.week:02d} {topic_id} run-{run_id}"
    path = write_note(root / cfg['logseq_pages'], name,
                      digest)
    db.execute('INSERT OR REPLACE INTO digests VALUES (?,?,?)', (run_id, topic_id, str(path)))
    db.execute('DELETE FROM pending_digests WHERE run_id=? AND topic=?', (run_id, topic_id))
    db.commit()


def _recover_legacy_pending(db, cfg):
    """Retrouver les synthèses manquantes de runs V1 antérieurs à pending_digests."""
    names = {topic['id']: topic['name'] for topic in cfg['topics']}
    rows = db.execute("""
        SELECT DISTINCT d.run_id, d.topic
        FROM decisions d JOIN runs r ON r.id=d.run_id
        WHERE r.status IN ('failed', 'partial') AND d.status='done'
          AND NOT EXISTS(SELECT 1 FROM digests g
                         WHERE g.run_id=d.run_id AND g.topic=d.topic)
          AND NOT EXISTS(SELECT 1 FROM pending_digests q
                         WHERE q.run_id=d.run_id AND q.topic=d.topic)
    """).fetchall()
    for row in rows:
        notes = []
        completed = db.execute("""
            SELECT p.id, p.payload, p.analysis, p.basis, d.score
            FROM decisions d JOIN papers p ON p.id=d.paper_id
            WHERE d.run_id=? AND d.topic=? AND d.status='done'
              AND p.analysis IS NOT NULL
            ORDER BY d.score DESC
        """, (row['run_id'], row['topic'])).fetchall()
        for item in completed:
            paper = json.loads(item['payload'])
            notes.append({
                'id': 'BW Article ' + item['id'],
                'title': paper['title'],
                'doi': paper.get('doi', ''),
                'analysis': item['analysis'],
                'basis': item['basis'],
                'score': item['score'],
            })
        if notes:
            db.execute('INSERT OR IGNORE INTO pending_digests VALUES (?,?,?,?)',
                       (row['run_id'], row['topic'], names.get(row['topic'], row['topic']),
                        json.dumps(notes, ensure_ascii=False)))
    db.commit()


def resume_digests(root, cfg):
    """Reprendre les synthèses en attente, sans recherche, scoring, Zotero ou PDF."""
    root = Path(root)
    data = root / 'data'
    data.mkdir(exist_ok=True)
    with FileLock(str(data / 'run.lock'), timeout=0):
        db = connect(data / 'watch.db')
        try:
            _recover_legacy_pending(db, cfg)
            pending = db.execute(
                'SELECT run_id, topic, topic_name, notes_json FROM pending_digests ORDER BY run_id, topic'
            ).fetchall()
            if not pending:
                return 'success'
            llm = LLM(cfg['max_llm_calls_per_run'])
            llm.diagnostics_dir = root / 'data/llm'
            if cfg.get('llm'): llm.configure(cfg['llm'])
            llm.methods, versions = methods(root)
            failures = 0
            for row in pending:
                try:
                    topic = next((t for t in cfg['topics'] if t['id'] == row['topic']), {'id': row['topic']})
                    snapshot(db, row['run_id'], topic, versions, 'resume')
                    _write_digest(db, root, cfg, llm, row['run_id'], row['topic'],
                                  row['topic_name'], json.loads(row['notes_json']))
                    db.execute('INSERT INTO events VALUES (?,?,?)',
                               (row['run_id'], now(), 'Synthèse reprise avec succès'))
                    db.commit()
                except BudgetError as error:
                    print(str(error), flush=True)
                    return 'partial'
                except Exception as error:
                    failures += 1
                    db.execute('INSERT INTO events VALUES (?,?,?)',
                               (row['run_id'], now(), 'Synthèse toujours en attente : ' + type(error).__name__))
                    db.commit()
            if getattr(llm, 'usage', None):
                print(f"LLM tokens reprise : {llm.usage['total_tokens']} "
                      f"(raisonnement : {llm.usage['reasoning_tokens']})", flush=True)
            return 'partial' if failures else 'success'
        finally:
            db.close()


def sync_pdfs(root, cfg):
    """Rattacher les PDF déjà présents à Zotero Desktop, sans OpenAlex ni LLM.

    La table pdf_imports enregistre uniquement les importations réussies.
    La vérification des attachements existants reste assurée par Zotero.attach.
    """
    mode = cfg.get('zotero', {}).get(
        'attachment_mode', os.getenv('ZOTERO_ATTACHMENT_MODE', 'remote')
    )
    if mode != 'local':
        print('sync-pdfs : mode Zotero local requis '
              '(zotero.attachment_mode: local ou ZOTERO_ATTACHMENT_MODE=local)', flush=True)
        return 'partial'

    root = Path(root)
    data = root / 'data'
    data.mkdir(exist_ok=True)
    with FileLock(str(data / 'run.lock'), timeout=0):
        db = connect(data / 'watch.db')
        try:
            db.execute('CREATE TABLE IF NOT EXISTS pdf_imports '
                       '(paper_id TEXT PRIMARY KEY, zotero_key TEXT NOT NULL)')
            db.commit()
            rows = db.execute("""
                SELECT p.id, p.zotero_key
                FROM papers p
                LEFT JOIN pdf_imports i ON i.paper_id=p.id AND i.zotero_key=p.zotero_key
                WHERE p.zotero_key IS NOT NULL AND i.paper_id IS NULL
                ORDER BY p.rowid
            """).fetchall()
            pending = [
                (row['id'], row['zotero_key'], data / 'pdf' / (row['id'] + '.pdf'))
                for row in rows
                if (data / 'pdf' / (row['id'] + '.pdf')).is_file()
            ]
            if not pending:
                print('sync-pdfs : aucun PDF local en attente', flush=True)
                return 'success'

            try:
                zot = Zotero()
                if 'zotero' in cfg:
                    zot.configure(cfg['zotero'])
            except Exception as error:
                print('sync-pdfs : connexion Zotero impossible '
                      f'({type(error).__name__}) ; fichiers conservés localement', flush=True)
                return 'partial'

            synced, failures = 0, 0
            for paper_id, zotero_key, pdf_path in pending:
                try:
                    zot.attach(zotero_key, pdf_path)
                    db.execute('INSERT OR REPLACE INTO pdf_imports VALUES (?,?)',
                               (paper_id, zotero_key))
                    db.commit()
                    synced += 1
                    print(f'sync-pdfs : PDF {paper_id} rattaché à Zotero', flush=True)
                except Exception as error:
                    failures += 1
                    print(f'sync-pdfs : PDF {paper_id} en attente '
                          f'({type(error).__name__}) ; fichier conservé', flush=True)

            print(f'sync-pdfs : {synced} PDF synchronisé(s), '
                  f'{failures} échec(s)', flush=True)
            return 'partial' if failures else 'success'
        finally:
            db.close()


def run(root,cfg,dry=False):
    root=Path(root); data=root/'data'; data.mkdir(exist_ok=True)
    with FileLock(str(data/'run.lock'),timeout=0):
        prompts, versions = methods(root)
        db=connect(data/'watch.db'); llm=LLM(cfg['max_llm_calls_per_run']); zot=None if dry else Zotero()
        llm.diagnostics_dir = root / 'data/llm'
        if cfg.get('llm'): llm.configure(cfg['llm'])
        llm.methods = prompts
        if not dry and 'zotero' in cfg: zot.configure(cfg['zotero'])
        rid=db.execute('INSERT INTO runs(started,status) VALUES (?,?)',(now(),'running')).lastrowid; db.commit(); errors=[]
        def event(msg):
            db.execute('INSERT INTO events VALUES (?,?,?)',(rid,now(),msg)); db.commit(); print(msg,flush=True)
        attempted_pdfs=set()
        local_unavailable=False
        def attach_cached(paper_id,key,path):
            nonlocal local_unavailable
            if (paper_id,key) in attempted_pdfs: return
            attempted_pdfs.add((paper_id,key))
            if local_unavailable:
                event(f'PDF {paper_id}: import en attente (Zotero indisponible)'); return
            try:
                zot.attach(key,path)
                db.execute('INSERT OR REPLACE INTO pdf_imports VALUES (?,?)',(paper_id,key)); db.commit()
            except Exception as e:
                errors.append(type(e).__name__)
                if isinstance(e, ConnectionError) or type(e).__name__ == 'ConnectError':
                    local_unavailable=True
                event(f'PDF {paper_id}: import en attente ({type(e).__name__}); fichier conservé localement')
        try:
            if not dry and getattr(zot,'attachment_mode',None) == 'local':
                db.execute('CREATE TABLE IF NOT EXISTS pdf_imports (paper_id TEXT PRIMARY KEY, zotero_key TEXT NOT NULL)'); db.commit()
                for row in db.execute('SELECT p.id,p.zotero_key FROM papers p LEFT JOIN pdf_imports a ON a.paper_id=p.id AND a.zotero_key=p.zotero_key WHERE p.zotero_key IS NOT NULL AND a.paper_id IS NULL').fetchall():
                    path=data/'pdf'/(row['id']+'.pdf')
                    if path.is_file(): attach_cached(row['id'],row['zotero_key'],path)
            for t in cfg['topics']:
                if not t.get('enabled',True): continue
                manifest = snapshot(db, rid, t, versions, 'dry-run' if dry else 'run')
                event(f'{t["id"]}: recherche bibliographique')
                llm.profile = t.get('profile_context')
                candidates=[]; start=(date.today()-timedelta(days=cfg['lookback_days'])).isoformat()
                for source in t['sources']:
                    for query in t['queries']:
                        try: candidates.extend(SOURCES[source](query,start,cfg['max_results_per_query']))
                        except Exception as e: errors.append(type(e).__name__); event(f'{source}: échec {type(e).__name__}')
                event(f'{t["id"]}: évaluation de la pertinence')
                ranked=[]
                for p in dedup(p for p in candidates if p.title):
                    db.execute('INSERT OR IGNORE INTO papers(id,payload) VALUES (?,?)',(p.key,json.dumps(asdict(p),ensure_ascii=False)))
                    quota_hit=False
                    try: score,reason=llm.score(p,t); status='eligible' if score>=t['threshold'] else 'excluded'; ranked.append((score,p,reason)) if status=='eligible' else None
                    except BudgetError:
                        raise
                    except LLMQuotaError as e:
                        score,reason,status=0,type(e).__name__,'error'
                        errors.append(reason)
                        quota_hit=True
                    except Exception as e:
                        score,reason,status=0,type(e).__name__,'error'
                        errors.append(reason)
                    db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?)',(rid,t['id'],p.key,score,reason,status,'')); db.commit()
                    if quota_hit:
                        event(f'{t["id"]}: scoring arrêté après quota LLM ({reason}); relancer run plus tard')
                        break
                selected=sorted(ranked,key=lambda x:x[0],reverse=True)[:t['max_selected']]; notes=[]
                for score,p,reason in selected:
                    event(f'{t["id"]}: traitement {p.key}')
                    try:
                        if dry: continue
                        collection=zot.collection('BiblioWatch - '+t['name']); key=zot.import_paper(p,collection)
                        db.execute('UPDATE papers SET zotero_key=? WHERE id=?',(key,p.key)); db.commit()
                        path,text,basis=fetch_pdf(p,data/'pdf',cfg['max_pdf_mb'],cfg['max_text_chars'])
                        if path and getattr(zot,'attachment_mode',None) == 'local':
                            attach_cached(p.key,key,path)
                        elif path:
                            try: zot.attach(key,path)
                            except Exception as e: errors.append(type(e).__name__); event(f'PDF {p.key}: upload échoué ({type(e).__name__}); fichier conservé localement'); traceback.print_tb(e.__traceback__)
                        old=db.execute('SELECT analysis,basis FROM papers WHERE id=?',(p.key,)).fetchone()
                        source_hash=hashlib.sha256(text.encode('utf-8')).hexdigest()
                        if llm.profile:
                            context = json.dumps(llm.profile, sort_keys=True)
                            source_hash = hashlib.sha256((source_hash + context).encode()).hexdigest()
                        cached=None
                        if old['analysis'] and old['basis']==basis:
                            try:
                                cached=json.loads(old['analysis'])
                                if not isinstance(cached,dict) or cached.get('provenance') != manifest or cached.get('schema')!=6 or cached.get('source_hash')!=source_hash:
                                    cached=None
                            except (ValueError,TypeError):
                                cached=None
                        if cached is None:
                            excerpts=source_passages(text)
                            from .recovery import analyze
                            verified=analyze(llm, ANALYSIS_INSTRUCTION,{
                                'title':p.title, 'basis':basis, 'passages':[
                                    {'id':item['id'],'texte':item['texte']} for item in excerpts
                                ],
                                'partial_source':('tronqué' in basis or 'partiel' in basis.lower() or 'abstract' in basis.lower()),
                            }, text, excerpts)

                            cached={'schema':6,'source_hash':source_hash,'verified':verified}
                        else:
                            verified=cached['verified']
                        cached['provenance'] = manifest
                        analysis=json.dumps(cached,ensure_ascii=False)
                        db.execute('UPDATE papers SET analysis=?,basis=? WHERE id=?',(analysis,basis,p.key)); db.commit()
                        name='BW Article '+p.key; pages=root/cfg['logseq_pages']
                        article_note=render_article(p.title,p.doi,key,basis,verified)
                        write_note(pages,name,article_note)
                        notes.append({'id':name,'title':p.title,'doi':p.doi,'analysis':article_note,'basis':basis,'score':score})
                        db.execute("UPDATE decisions SET status='done' WHERE run_id=? AND topic=? AND paper_id=?",(rid,t['id'],p.key)); db.commit()
                    except BudgetError:
                        raise
                    except Exception as e:
                        detail = str(e) if isinstance(e,ZoteroWriteError) else type(e).__name__
                        traceback.print_tb(e.__traceback__)
                        errors.append(type(e).__name__); db.execute("UPDATE decisions SET status='error',error=? WHERE run_id=? AND topic=? AND paper_id=?",(detail,rid,t['id'],p.key)); db.commit(); event(f'Article {p.key}: {detail}')
                if not dry:
                    # Persister l'entrée avant l'appel LLM : une erreur 429
                    # ne supprime pas les fiches déjà réalisées.
                    db.execute('INSERT OR REPLACE INTO pending_digests VALUES (?,?,?,?)',
                               (rid, t['id'], t['name'], json.dumps(notes, ensure_ascii=False)))
                    db.commit()
                    try:
                        _write_digest(db, root, cfg, llm, rid, t['id'], t['name'], notes)
                    except BudgetError:
                        raise
                    except Exception as error:
                        errors.append(type(error).__name__)
                        event(f'{t["id"]}: synthèse en attente ({type(error).__name__}); utiliser bibliowatch resume')
                event(f'{t["id"]}: {len(candidates)} résultats, {len(selected)} sélectionnés, {len(notes)} analysés')
            if getattr(llm, 'usage', None):
                usage=llm.usage
                event(f"LLM tokens: entrée={usage['prompt_tokens']}, sortie={usage['completion_tokens']}, "
                      f"raisonnement={usage['reasoning_tokens']}, total={usage['total_tokens']}")
            status='partial' if errors else ('dry-run' if dry else 'success')
        except BudgetError as e:
            status = 'partial'
            errors.append(str(e))
            event(str(e))
        except KeyboardInterrupt: status='interrupted'; raise
        except Exception as e: status='failed'; errors.append(type(e).__name__); raise
        finally:
            db.execute('UPDATE runs SET ended=?,status=?,error=? WHERE id=?',(now(),status,', '.join(errors),rid)); db.commit(); db.close()
        return status
