"""Réserver avant chaque tentative, même si deux commandes partagent le dossier."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
import sqlite3
from uuid import uuid4


class BudgetError(RuntimeError):
    """Arrêt explicite sans inclure le contenu de la requête."""


NANO = 10**9


def ledger(folder):
    return Path(folder).parent / 'llm-budget.sqlite3'


@contextmanager
def transaction(path):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('''CREATE TABLE IF NOT EXISTS costs(
                id TEXT PRIMARY KEY, run TEXT, month TEXT, model TEXT,
                input INTEGER, output INTEGER, nano INTEGER NOT NULL)''')
            yield db
    except (OSError, sqlite3.Error, OverflowError) as exc:
        raise BudgetError('Budget LLM indisponible, vérifier le registre local') from exc


def summary(path):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute('''
            SELECT month AS mois, model AS modèle, run AS exécution,
                   SUM(input) AS entrée, SUM(output) AS sortie,
                   COUNT(*) - COUNT(input) AS incertaines,
                   SUM(nano) / 1e9 AS USD
            FROM costs GROUP BY month, model, run ORDER BY month DESC, MAX(rowid) DESC
        ''')]


class Budget:
    def __init__(self, config, model, folder):
        self.run = uuid4().hex
        self.path = ledger(folder)
        self.config = config
        self.rate = config['models'].get(model)

    def cost(self, prompt, completion):
        amount = (Decimal(str(self.rate['input_usd'])) * prompt +
                  Decimal(str(self.rate['output_usd'])) * completion) * 1000
        return int(amount.to_integral_value(rounding=ROUND_CEILING))

    def reserve(self, call_id, model, max_tokens):
        if self.rate is None:
            raise BudgetError('Budget LLM : tarif manquant pour le modèle actif')
        estimate = self.cost(self.rate['context_tokens'], max_tokens)
        with transaction(self.path) as db:
            month = datetime.now(timezone.utc).strftime('%Y-%m')
            for key, value, label in [('run', self.run, 'exécution'), ('month', month, 'mois UTC')]:
                if key + '_usd' in self.config:
                    used, = db.execute(f'SELECT COALESCE(SUM(nano),0) FROM costs WHERE {key}=?',
                                       (value,)).fetchone()
                    limit = Decimal(str(self.config[key + '_usd'])) * NANO
                    if used + estimate > limit:
                        raise BudgetError(f'Budget LLM insuffisant ({label}) : '
                                          f'{used / NANO:g} USD engagés, {estimate / NANO:g} USD requis')
            db.execute('INSERT INTO costs VALUES (?,?,?,?,NULL,NULL,?)',
                       (call_id, self.run, month, model, estimate))
        return estimate

    def cancel(self, call_id):
        with transaction(self.path) as db:
            db.execute('DELETE FROM costs WHERE id=?', (call_id,))

    def settle(self, call_id, estimate, usage):
        prompt = getattr(usage, 'prompt_tokens', None)
        completion = getattr(usage, 'completion_tokens', None)
        if any(type(n) is not int or n < 0 for n in (prompt, completion)):
            return  # Consommation inconnue : conserver la réservation entière.
        actual = self.cost(prompt, completion)
        with transaction(self.path) as db:
            db.execute('UPDATE costs SET input=?, output=?, nano=? WHERE id=?',
                       (prompt, completion, actual, call_id))
        if actual > estimate:
            raise BudgetError('Budget LLM : consommation supérieure à la réserve, vérifier les plafonds')
