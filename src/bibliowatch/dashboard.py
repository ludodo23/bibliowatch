import sys,json
from pathlib import Path
import streamlit as st
from bibliowatch.core import connect
root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve(); st.set_page_config(page_title='BiblioWatch',layout='wide'); st.title('BiblioWatch — veille scientifique'); db=connect(root/'data/watch.db')
page=st.sidebar.radio('Navigation',['Vue globale','Articles','Exécutions','Synthèses','Configuration'])
def rows(sql,args=()): return [dict(r) for r in db.execute(sql,args)]
if page=='Vue globale':
    runs=rows('SELECT * FROM runs ORDER BY id DESC'); st.caption('Actualiser la page pour les dernières données.'); cols=st.columns(4)
    for col,label,sql in zip(cols,['Articles uniques','Imports Zotero','Fiches analysées','Synthèses'],['SELECT count(*) FROM papers','SELECT count(*) FROM papers WHERE zotero_key IS NOT NULL','SELECT count(*) FROM papers WHERE analysis IS NOT NULL','SELECT count(*) FROM digests']): col.metric(label,db.execute(sql).fetchone()[0])
    if runs: st.write('Dernière exécution',runs[0]); st.dataframe(rows('SELECT status,count(*) AS nombre FROM decisions WHERE run_id=? GROUP BY status',(runs[0]['id'],)))
    else: st.info('Aucune exécution. Lancez bibliowatch run.')
elif page=='Articles':
    data=rows('SELECT d.*,p.payload,p.zotero_key,p.basis FROM decisions d JOIN papers p ON p.id=d.paper_id ORDER BY run_id DESC,score DESC'); st.dataframe([{**{k:v for k,v in r.items() if k!='payload'},'title':json.loads(r['payload'])['title']} for r in data])
elif page=='Exécutions': st.dataframe(rows('SELECT * FROM runs ORDER BY id DESC')); st.dataframe(rows('SELECT * FROM events ORDER BY at DESC LIMIT 500'))
elif page=='Synthèses':
    for r in rows('SELECT * FROM digests ORDER BY run_id DESC'):
        with st.expander(f"{r['topic']} — exécution {r['run_id']}"):
            p=Path(r['path']); st.markdown(p.read_text(encoding='utf-8') if p.exists() else 'Fichier absent')
else: st.code((root/'config/settings.yaml').read_text(encoding='utf-8'),language='yaml'); st.caption('Modifier ce fichier dans VS Code. Les secrets restent dans .env.')
db.close()
