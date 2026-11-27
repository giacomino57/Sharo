# SharoBooks

Applicazione web basata su FastAPI, SQLAlchemy, Alembic e Jinja2. Usa il
database SQLite `sharobooks.db` presente nella cartella del progetto.

## Avvio locale

Richiede Python 3.12 o successivo.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env
```

In un ambiente di produzione impostare `SHAROBOOKS_SECRET_KEY` con un valore
casuale non condiviso e `SHAROBOOKS_ENVIRONMENT=production`. In sviluppo è
disponibile una chiave locale predefinita.

Applicare le migrazioni e avviare il server:

```bash
alembic upgrade head
uvicorn sharobooks.main:app --reload
```

Aprire <http://127.0.0.1:8000>. Per creare un account:

```bash
python -m sharobooks.create_user
```

La password viene richiesta in modo interattivo e non viene salvata in chiaro.
Gli account bcrypt già presenti nella tabella `users` continuano a funzionare;
al primo accesso valido il relativo hash viene aggiornato ad Argon2.

## Database e migrazioni

I modelli del catalogo mappano le tabelle esistenti (`Libri`, `Autori`,
`Editori`, `Generi` e le relative tabelle di supporto). L'autenticazione usa la
tabella esistente `users`. Le migrazioni applicative registrano la propria
revisione in `sharobooks_alembic_version`, senza sovrascrivere la tabella
`alembic_version` già presente.

Per usare un altro database impostare `SHAROBOOKS_DATABASE_URL`. Le migrazioni
non vengono eseguite automaticamente all'avvio. La migrazione
`0002_author_birth_place` aggiunge il campo facoltativo `LuogoNascita` agli
autori, mentre `0003_author_death_place` aggiunge `LuogoMorte`; applicare le
migrazioni con `alembic upgrade head` prima di avviare la nuova versione.

## Test

```bash
pytest
```
# Sharo
