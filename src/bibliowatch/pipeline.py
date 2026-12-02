from pathlib import Path
from datetime import date,timedelta
from dataclasses import asdict
import json,re,traceback
from filelock import FileLock
from .core import connect,now,dedup,write_note,bullets
from .sources import SOURCES
from .services import LLM,Zotero,fetch_pdf,ZoteroWriteError

def run(root,cfg,dry=False):
    root=Path(root); data=root/'data'; data.mkdir(exist_ok=True)
    with FileLock(str(data/'run.lock'),timeout=0):
        db=connect(data/'watch.db'); llm=LLM(cfg['max_llm_calls_per_run']); zot=None if dry else Zotero()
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
                event(f'{t["id"]}: recherche bibliographique')
                candidates=[]; start=(date.today()-timedelta(days=cfg['lookback_days'])).isoformat()
                for source in t['sources']:
                    for query in t['queries']:
                        try: candidates.extend(SOURCES[source](query,start,cfg['max_results_per_query']))
                        except Exception as e: errors.append(type(e).__name__); event(f'{source}: échec {type(e).__name__}')
                event(f'{t["id"]}: évaluation de la pertinence')
                ranked=[]
                for p in dedup(p for p in candidates if p.title):
                    db.execute('INSERT OR IGNORE INTO papers(id,payload) VALUES (?,?)',(p.key,json.dumps(asdict(p),ensure_ascii=False)))
                    try: score,reason=llm.score(p,t); status='eligible' if score>=t['threshold'] else 'excluded'; ranked.append((score,p,reason)) if status=='eligible' else None
                    except Exception as e: score,reason,status=0,type(e).__name__,'error'; errors.append(reason)
                    db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?)',(rid,t['id'],p.key,score,reason,status,'')); db.commit()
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
                        analysis=old['analysis'] if old['analysis'] and old['basis']==basis else llm.ask('Rédige une fiche: objectif, méthode, résultats, limites, niveau de preuve. Cite les pages uniquement si présentes. Signale les informations absentes.',{'title':p.title,'basis':basis,'text':text})
                        db.execute('UPDATE papers SET analysis=?,basis=? WHERE id=?',(analysis,basis,p.key)); db.commit()
                        name='BW Article '+p.key; pages=root/cfg['logseq_pages']; write_note(pages,name,f'type:: article-scientifique\n\n- {p.title}\n- DOI: {p.doi}\n- Zotero: zotero://select/library/items/{key}\n- Source: {basis}\n'+bullets(analysis)+'\n')
                        notes.append({'id':name,'title':p.title,'doi':p.doi,'analysis':analysis,'basis':basis,'score':score})
                        db.execute("UPDATE decisions SET status='done' WHERE run_id=? AND topic=? AND paper_id=?",(rid,t['id'],p.key)); db.commit()
                    except Exception as e:
                        detail = str(e) if isinstance(e,ZoteroWriteError) else type(e).__name__
                        traceback.print_tb(e.__traceback__)
                        if isinstance(e, KeyError):
                            print(f'Missing key: {e!s}', flush=True)
                        errors.append(type(e).__name__); db.execute("UPDATE decisions SET status='error',error=? WHERE run_id=? AND topic=? AND paper_id=?",(detail,rid,t['id'],p.key)); db.commit(); event(f'Article {p.key}: {detail}')
                if not dry:
                    digest=llm.ask('Synthèse transversale: convergences, divergences, limites, pistes. Utilise uniquement les fiches fournies et leurs identifiants.',notes) if notes else 'Aucun article analysé pour cette exécution.'
                    week=date.today().isocalendar(); name=f"BW {week.year}-W{week.week:02d} {t['id']} run-{rid}"
                    path=write_note(root/cfg['logseq_pages'],name,f'- Thème: {t["name"]}\n- Articles analysés: {len(notes)}\n'+bullets(digest)+'\n'+''.join(f'- [[{n["id"]}]] — {n["title"]}\n' for n in notes)); db.execute('INSERT INTO digests VALUES (?,?,?)',(rid,t['id'],str(path))); db.commit()
                event(f'{t["id"]}: {len(candidates)} résultats, {len(selected)} sélectionnés, {len(notes)} analysés')
            status='partial' if errors else ('dry-run' if dry else 'success')
        except KeyboardInterrupt: status='interrupted'; raise
        except Exception as e: status='failed'; errors.append(type(e).__name__); raise
        finally:
            db.execute('UPDATE runs SET ended=?,status=?,error=? WHERE id=?',(now(),status,', '.join(errors),rid)); db.commit(); db.close()
        return status
