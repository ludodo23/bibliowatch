import shutil
import pytest
from bibliowatch.methods import BUILTINS, instruction
from bibliowatch.skills import SkillLoader, SkillError
from bibliowatch.scientific import ANALYSIS_INSTRUCTION, DIGEST_INSTRUCTION


def test_builtin_methods():
    methods = SkillLoader(BUILTINS).load_all()
    assert len(methods) == 3
    assert {m.version for m in methods.values()} == {'1.1.0'}
    assert instruction('article-analysis') == ANALYSIS_INSTRUCTION
    assert instruction('weekly-review') == DIGEST_INSTRUCTION
    assert '0 à 100' in instruction('screening')


def test_edit_method_without_code(tmp_path):
    root = shutil.copytree(BUILTINS, tmp_path / 'skills')
    path = root / 'scientific-screening/templates/prompt.txt'
    path.write_text('Test')
    assert instruction('screening', root).endswith(' Test')
    path.write_text('')
    with pytest.raises(SkillError, match='vide'):
        instruction('screening', root)
