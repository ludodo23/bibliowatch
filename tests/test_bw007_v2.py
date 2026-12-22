from bibliowatch.excerpts import _v2_join, _v2_candidates, _pick_bw007_v2


def test_reconstruct_lines():
    assert _v2_join(['The model cor-', 'rects the stress.']) == 'The model corrects the stress.'


def test_sections_and_provenance():
    pages = [(1, ['Author affiliation', 'Abstract',
                  'This study proposes a new turbulence cor-',
                  'rection for separated turbulent flows.',
                  '1. Introduction', 'Previous studies use conventional models.']),
             (2, ['2. Methods', 'The numerical solver uses a structured mesh.',
                  '3. Results', 'The new model reduces the baseline error by 20 percent.',
                  '4. Conclusion', 'The method remains limited to the tested geometry.',
                  'References', 'This reference must not appear in the evidence.'])]
    candidates = _v2_candidates(pages)
    text = _pick_bw007_v2(candidates, 5000)
    assert '[Page 1] This study proposes a new turbulence correction' in text
    assert '[Page 2] The numerical solver' in text
    assert '20 percent' in text
    assert 'Author affiliation' not in text
    assert 'This reference' not in text
    assert len(text) <= 5000
    assert text == _pick_bw007_v2(candidates, 5000)
