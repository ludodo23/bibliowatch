from bibliowatch.scientific import ANALYSIS_INSTRUCTION, ANALYSIS_PROMPTS


def test_baseline_unchanged():
    assert ANALYSIS_PROMPTS['baseline'] == ANALYSIS_INSTRUCTION
    assert 'GRILLE BW006' not in ANALYSIS_INSTRUCTION


def test_experimental_prompt_extends_baseline():
    variant = ANALYSIS_PROMPTS['bw006']
    assert variant.startswith(ANALYSIS_INSTRUCTION)
    grid = variant[len(ANALYSIS_INSTRUCTION):]
    for term in ('solveur', 'maillage', 'y+', 'comparateur', 'passage exact'):
        assert term in grid
