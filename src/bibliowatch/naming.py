"""Restricted, non-executable Zotero-style filename templates."""
import re

DEFAULT_TEMPLATE = '{{ firstCreator suffix=" - " }}{{ year suffix=" - " }}{{ title truncate="100" }}'
FIELDS = ('firstCreator', 'year', 'title', 'journal', 'doi')
TOKEN = re.compile(r'\{\{\s*(\w+)(.*?)\}\}', re.S)
OPTION = re.compile(r'\s+(prefix|suffix|truncate)="([^"]*)"')

def render_filename(template, data):
    if not isinstance(template, str) or not template.strip() or len(template) > 2000:
        raise ValueError('Modèle vide ou trop long')
    creators = data.get('creators') or []
    authors = [c for c in creators if c.get('creatorType') == 'author'] or creators
    creator = (authors[0].get('lastName') or authors[0].get('name') or '') if authors else ''
    if creator and len(authors) > 1:
        creator += ' et al.'
    year = re.search(r'\b\d{4}\b', data.get('date') or '')
    values = dict(firstCreator=creator, year=year.group() if year else '',
                  title=data.get('title') or '', journal=data.get('publicationTitle') or '',
                  doi=data.get('DOI') or '')
    def substitute(match):
        field, tail = match.groups()
        if field not in FIELDS:
            raise ValueError('Variable inconnue : ' + field)
        options = {}
        while tail.strip():
            option = OPTION.match(tail)
            if not option or option[1] in options:
                raise ValueError('Option invalide : ' + tail.strip())
            options[option[1]] = option[2]
            tail = tail[option.end():]
        value = values[field].strip()
        if 'truncate' in options:
            n = options['truncate']
            if not n.isascii() or not n.isdigit() or not 1 <= int(n) <= 1000:
                raise ValueError('truncate doit être compris entre 1 et 1000')
            value = value[:int(n)].rstrip()
        return options.get('prefix','') + value + options.get('suffix','') if value else ''
    remainder = TOKEN.sub('', template)
    if '{' in remainder or '}' in remainder:
        raise ValueError('Accolades invalides')
    name = TOKEN.sub(substitute, template)
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')
    if name.lower().endswith('.pdf'):
        name = name[:-4]
    name = name[:180].rstrip(' .')
    while len(name.encode('utf-8')) > 240:
        name = name[:-1]
    if re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])', name.split('.')[0]):
        name = '_' + name
    return (name or 'article') + '.pdf'

def naming_settings(config):
    settings = config.get('pdf_naming', {})
    enabled = settings.get('enabled', True)
    template = settings.get('template', DEFAULT_TEMPLATE)
    if type(enabled) is not bool:
        raise ValueError('pdf_naming.enabled doit être un booléen')
    render_filename(template, {})
    return enabled, template
