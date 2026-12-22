import json
from pathlib import Path
import pytest
import yaml
from bibliowatch.scientific import source_passages, verified_analysis
from bibliowatch.reference import check_documents

MANIFEST = Path(__file__).parents[1] / 'corpus/bw003/reference.yaml'


def test_reference_status_and_identity(tmp_path):
    ref = yaml.safe_load(MANIFEST.read_text(encoding='utf-8'))
    assert ref['review'] in ('pending_human', 'verified')
    assert len({x['sha256'] for x in ref['documents'].values()}) == 2
    (tmp_path / 'les.pdf').write_bytes(b'wrong version')
    with pytest.raises(ValueError, match='empreinte'):
        check_documents(MANIFEST, tmp_path)


@pytest.mark.parametrize('bad', ['{', '{"objectif":["bad"]}', '{"objectif":[]}'])
def test_invalid_response(bad):
    with pytest.raises(ValueError):
        verified_analysis(bad, 'test', [])


def test_comparator_and_page_boundary():
    source = '[Page 1] Earlier approaches miss the local flux.\n[Page 2] Our model resolves this flux.'
    claim = dict(affirmation='Difficulté des approches précédentes.', passage_id='P1',
                 indice_cible='Earlier approaches', cible='comparateurs')
    record = verified_analysis(json.dumps({'limites':[claim, dict(claim, passage_id='P2')]}),
                               source, source_passages(source))
    assert record['attributions_rejetees'] == 1
    assert record['limites'][0]['page'] == '1'
    assert record['limites'][0]['cible'] == 'comparateurs'
