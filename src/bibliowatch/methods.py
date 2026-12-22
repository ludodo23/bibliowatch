"""Consignes versionnées distribuées avec BiblioWatch."""
from pathlib import Path

from .skills import SkillError, SkillLoader

BUILTINS = Path(__file__).parent / 'resources' / 'skills'


def instruction(name, root=BUILTINS, template='prompt'):
    skill = SkillLoader(root).load('scientific-' + name)
    text = skill.resources.get(template, '').strip()
    if not text:
        raise SkillError(f'{skill.name} : modèle {template} absent ou vide')
    return skill.instructions + ' ' + text
