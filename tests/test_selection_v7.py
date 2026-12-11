from bibliowatch.selection_v7 import select_v7

def test_v7_context():
    index = [
        dict(id='I1', page=1, role='abstract', text='This study proposes a symbolic turbulence closure.'),
        dict(id='I2', page=3, role='methode', text='The RANS simulations use the simpleFoam solver. The structured mesh contains 120 cells in each direction. The first-cell y+ does not exceed 1.6.'),
        dict(id='I3', page=4, role='resultats', text='The proposed model reproduces the energy flux and backscatter accurately.'),
        dict(id='I4', page=5, role='stop', text='This reference describes another turbulence model.'),
    ]
    text, trace = select_v7(index, 5000)
    assert (text, trace) == select_v7(index, 5000)
    assert len(text) <= 5000
    assert 'another turbulence' not in text
    protocol = [r for r in trace if r['index_id'] == 'I2']
    assert len(protocol) == 3
    assert len({r['group_id'] for r in protocol}) == 1
    assert all(r['text'] in next(i['text'] for i in index if i['id']==r['index_id']) for r in trace)
    assert len(select_v7(index, 200)[0]) <= 200

def test_v7_rejects_corrupted_formula():
    index = [dict(id='I1', page=1, role='abstract', text='This study proposes a symbolic turbulence closure.'),
             dict(id='I2', page=2, role='resultats', text='The model predicts ∂t R = 6 3456 ∇u and improves accuracy.')]
    text, _ = select_v7(index, 5000)
    assert '3456' not in text
