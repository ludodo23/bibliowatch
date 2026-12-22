import requests, os
import time
from .core import Paper, normalize_doi

def get(url, params):
    """Une seule reprise pour les erreurs temporaires de passerelle ou de service."""
    response = requests.get(url, params=params, timeout=45)
    if response.status_code in (502, 503, 504):
        delay = response.headers.get('Retry-After', '2')
        # Ne jamais reprendre avant le délai annoncé, ni bloquer une veille longue.
        if delay.isascii() and delay.isdigit() and len(delay) <= 2 and int(delay) <= 10:
            time.sleep(int(delay))
            response = requests.get(url, params=params, timeout=45)
    response.raise_for_status()
    return response.json()

def abstract(index):
    return ' '.join(word for _,word in sorted((i,w) for w,positions in (index or {}).items() for i in positions))

def openalex(query,start,limit):
    params={'search':query,'filter':f'from_publication_date:{start}','per-page':min(limit,200),'sort':'publication_date:desc'}
    if os.getenv('OPENALEX_API_KEY'): params['api_key']=os.environ['OPENALEX_API_KEY']
    for w in get('https://api.openalex.org/works',params).get('results',[]):
        loc=w.get('best_oa_location') or {}; primary=w.get('primary_location') or {}
        yield Paper(title=w.get('title') or '',doi=normalize_doi(w.get('doi')),uid=w['id'],abstract=abstract(w.get('abstract_inverted_index')),authors=[a['author']['display_name'] for a in w.get('authorships',[])],date=w.get('publication_date') or '',journal=(primary.get('source') or {}).get('display_name',''),url=primary.get('landing_page_url') or w['id'],pdf=loc.get('pdf_url') or '',source='openalex')

def europe_pmc(query,start,limit):
    q=f'({query}) AND FIRST_PDATE:[{start} TO 3000-01-01]'
    for w in get('https://www.ebi.ac.uk/europepmc/webservices/rest/search',{'query':q,'format':'json','resultType':'core','pageSize':min(limit,1000),'sort':'FIRST_PDATE desc'}).get('resultList',{}).get('result',[]):
        urls=(w.get('fullTextUrlList') or {}).get('fullTextUrl',[])
        pdf=next((u['url'] for u in urls if u.get('documentStyle')=='pdf' and u.get('availabilityCode')=='OA'),'')
        yield Paper(title=w.get('title') or '',doi=normalize_doi(w.get('doi')),uid=w.get('id',''),abstract=w.get('abstractText') or '',authors=[a.get('fullName','') for a in (w.get('authorList') or {}).get('author',[])],date=w.get('firstPublicationDate',''),journal=w.get('journalTitle',''),url='https://europepmc.org/article/'+w.get('source','MED')+'/'+w.get('id',''),pdf=pdf,source='europe_pmc')
SOURCES={'openalex':openalex,'europe_pmc':europe_pmc}
