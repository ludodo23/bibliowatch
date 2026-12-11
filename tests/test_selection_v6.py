from bibliowatch.selection_v6 import select_v6

def test_v6_selection():
    rows = [
        ('front', 'Richard P. Example, Department of Engineering, University of Example.'),
        ('abstract', 'This study proposes a symbolic turbulence closure.'),
        ('methode', 'The RANS solver uses a structured mesh of 120 cells.'),
        ('methode', 'The first cell has a y+ value below 1.6.'),
        ('methode', 'The symbolic model is constructed using sparse regression.'),
        ('resultats', 'The model improves velocity prediction by 20 percent.'),
        ('conclusion', 'The correction suffers from non-uniqueness.'),
        ('stop', 'This reference describes another turbulence model.'),
    ]
    index = [dict(id=f'I{i}', page=1, role=role, text=text)
             for i, (role,text) in enumerate(rows)]
    text, trace = select_v6(index, 5000)
    assert len(text) <= 5000
    assert (text,trace) == select_v6(index,5000)
    assert 'Richard' not in text
    assert 'another turbulence' not in text
    assert 'y+ value' in text
    assert set(x['category'] for x in trace) == {'abstract','model','protocol','results','limits'}
    assert all(x['text'] in next(i['text'] for i in index if i['id']==x['index_id']) for x in trace)
    short,_ = select_v6(index, 200)
    assert len(short) <= 200
