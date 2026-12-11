from bibliowatch.selection import select_v5

def test_selection_v5():
    index = [
        dict(id='I1', page=1, role='abstract', text='This study proposes a symbolic turbulence closure.'),
        dict(id='I2', page=3, role='methode', text='The computational mesh contains 120 cells in each direction.'),
        dict(id='I3', page=4, role='methode', text='The spline grid resolution is adjusted during training.'),
        dict(id='I4', page=5, role='methode', text='The model improves the reference velocity prediction by 20 percent.'),
        dict(id='I5', page=6, role='stop', text='This reference describes another turbulence closure.'),
    ]
    text, trace = select_v5(index, 5000)
    assert len(text) <= 5000
    assert (text, trace) == select_v5(index, 5000)
    assert 'symbolic turbulence closure' in text
    assert '120 cells' in text
    assert 'another turbulence closure' not in text
    assert 'mesh' in next(x for x in trace if x['index_id']=='I2')['features']
    assert 'mesh' not in next(x for x in trace if x['index_id']=='I3')['features']
    assert all(x['text'] in next(i['text'] for i in index if i['id']==x['index_id']) for x in trace)
    short, _ = select_v5(index, 180)
    assert len(short) <= 180
