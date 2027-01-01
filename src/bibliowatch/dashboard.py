import sys,json,os,tempfile
import yaml
from bibliowatch.naming import DEFAULT_TEMPLATE, render_filename
from pathlib import Path
import streamlit as st
from bibliowatch.core import connect
from bibliowatch.budget import ledger, summary
root = Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
logo = root / 'assets/bibliowatch-logo.svg'
favicon = root / 'assets/bibliowatch-favicon.svg'
st.set_page_config(
    page_title='BiblioWatch',
    page_icon=str(favicon) if favicon.exists() else '📚',
    layout='wide',
)
if logo.exists():
    st.image(str(logo), width=130)
st.title('BiblioWatch — veille scientifique')
db = connect(root / 'data/watch.db')
page=st.sidebar.radio('Navigation',['Vue globale','Articles','Exécutions','Synthèses','Configuration'])
def rows(sql,args=()): return [dict(r) for r in db.execute(sql,args)]
if page=='Vue globale':
    runs=rows('SELECT * FROM runs ORDER BY id DESC'); st.caption('Actualiser la page pour les dernières données.'); cols=st.columns(4)
    for col,label,sql in zip(cols,['Articles uniques','Imports Zotero','Fiches analysées','Synthèses'],['SELECT count(*) FROM papers','SELECT count(*) FROM papers WHERE zotero_key IS NOT NULL','SELECT count(*) FROM papers WHERE analysis IS NOT NULL','SELECT count(*) FROM digests']): col.metric(label,db.execute(sql).fetchone()[0])
    if runs: st.write('Dernière exécution',runs[0]); st.dataframe(rows('SELECT status,count(*) AS nombre FROM decisions WHERE run_id=? GROUP BY status',(runs[0]['id'],)))
    else: st.info('Aucune exécution. Lancez bibliowatch run.')
    costs = summary(ledger(root / 'data/llm'))
    if costs:
        st.subheader('Coût LLM estimé par exécution et modèle (mois UTC)')
        if any(row['incertaines'] for row in costs):
            st.warning('Appels en cours ou sans consommation connue : réserves incluses dans le total USD.')
        st.dataframe(costs)
elif page=='Articles':
    data=rows('SELECT d.*,p.payload,p.zotero_key,p.basis FROM decisions d JOIN papers p ON p.id=d.paper_id ORDER BY run_id DESC,score DESC'); st.dataframe([{**{k:v for k,v in r.items() if k!='payload'},'title':json.loads(r['payload'])['title']} for r in data])
elif page=='Exécutions': st.dataframe(rows('SELECT * FROM runs ORDER BY id DESC')); st.dataframe(rows('SELECT * FROM events ORDER BY at DESC LIMIT 500'))
elif page=='Synthèses':
    for r in rows('SELECT * FROM digests ORDER BY run_id DESC'):
        with st.expander(f"{r['topic']} — exécution {r['run_id']}"):
            p=Path(r['path']); st.markdown(p.read_text(encoding='utf-8') if p.exists() else 'Fichier absent')
else:
    path = root/'config/settings.yaml'
    cfg = yaml.safe_load(path.read_text(encoding='utf-8'))
    zot = cfg.get('zotero', {})
    naming = zot.get('pdf_naming', {})
    st.subheader('Zotero — pièces jointes')
    modes = ['remote', 'local', 'none']
    current = zot.get('attachment_mode', os.getenv('ZOTERO_ATTACHMENT_MODE','remote'))
    mode = st.selectbox('Mode d’importation', modes, index=modes.index(current) if current in modes else 0)
    enabled = st.checkbox('Renommer les PDF (import local)', value=naming.get('enabled',True))
    template = st.text_area('Modèle de renommage', value=naming.get('template',DEFAULT_TEMPLATE), disabled=not enabled)
    st.caption('Variables : firstCreator, year, title, journal, doi. Options : prefix, suffix, truncate.')
    sample = {'creators':[{'lastName':'Durand','creatorType':'author'},{'lastName':'Martin','creatorType':'author'}],
              'date':'2026', 'title':'Physics-informed turbulence modeling',
              'publicationTitle':'Journal of Computational Physics','DOI':'10.1234/example'}
    valid = True
    try:
        preview = render_filename(template,sample)
        st.code(preview if enabled else 'c7cbd64a2cffca3b2e5bf2a4.pdf')
    except ValueError as exc:
        valid = False
        st.error(str(exc))
    if st.button('Enregistrer les paramètres Zotero', disabled=not valid):
        # Reload to preserve other settings changed since page load.
        latest = yaml.safe_load(path.read_text(encoding='utf-8'))
        latest.setdefault('zotero', {}).update(attachment_mode=mode, pdf_naming={'enabled':enabled,'template':template})
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as handle:
            tmp = Path(handle.name)
            yaml.safe_dump(latest,handle,allow_unicode=True,sort_keys=False)
        try:
            os.replace(tmp,path)
        finally:
            tmp.unlink(missing_ok=True)
        st.success('Paramètres enregistrés. Appliqués à la prochaine veille.')
    with st.expander('Configuration YAML'):
        st.code(path.read_text(encoding='utf-8'),language='yaml')
    st.caption('Les secrets restent dans .env. L’enregistrement YAML ne conserve pas les commentaires.')
db.close()
