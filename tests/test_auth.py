import asyncio
import re

import bcrypt
import httpx
import pytest
from sqlalchemy import inspect, select

from sharobooks.config import load_settings
from sharobooks.database import create_database_engine, create_session_factory
from sharobooks.main import create_app
from sharobooks.models import Author, Base, Book, Genre, Magazine, Opera, Publisher, User
from sharobooks.security import hash_password, verify_password


def test_books_and_magazines_inherit_abstract_work_model(tmp_path) -> None:
    engine = create_database_engine(f"sqlite:///{tmp_path / 'works.db'}")
    Base.metadata.create_all(engine)

    inspector = inspect(engine)
    assert issubclass(Book, Opera)
    assert issubclass(Magazine, Opera)
    assert Opera.__abstract__
    assert "Opera" not in inspector.get_table_names()

    books_columns = {
        column["name"]: column for column in inspector.get_columns("Libri")
    }
    magazine_columns = {
        column["name"]: column for column in inspector.get_columns("Riviste")
    }
    for column_name in ("Id", "Titolo", "AnnoPubblicazione", "Lingua", "DataInserimento"):
        assert column_name in books_columns
        assert column_name in magazine_columns
    assert books_columns["AnnoPubblicazione"]["nullable"] is False
    assert magazine_columns["AnnoPubblicazione"]["nullable"] is True
    engine.dispose()


def test_argon2_password_hash_round_trip() -> None:
    hashed = hash_password("a-long-test-password")
    assert hashed.startswith("$argon2")
    assert verify_password("a-long-test-password", hashed) == (True, None)
    assert verify_password("wrong-password", hashed) == (False, None)


def test_bcrypt_password_hash_is_verified_and_upgraded() -> None:
    legacy_hash = bcrypt.hashpw(b"a-long-test-password", bcrypt.gensalt()).decode()
    valid, replacement_hash = verify_password("a-long-test-password", legacy_hash)
    assert valid
    assert replacement_hash is not None
    assert replacement_hash.startswith("$argon2")
    assert verify_password("a-long-test-password", replacement_hash) == (True, None)


def test_production_rejects_placeholder_secret(monkeypatch) -> None:
    monkeypatch.setenv("SHAROBOOKS_ENVIRONMENT", "production")
    monkeypatch.setenv("SHAROBOOKS_SECRET_KEY", "change-me-in-production")
    with pytest.raises(RuntimeError, match="SHAROBOOKS_SECRET_KEY"):
        load_settings()


def test_swagger_docs_expose_application_routes() -> None:
    app = create_app(secret_key="test-secret")

    async def verify_docs() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            docs = await client.get("/docs")
            assert docs.status_code == 200
            assert "swagger-ui" in docs.text.lower()

            response = await client.get("/openapi.json")
            assert response.status_code == 200
            paths = response.json()["paths"]
            assert "/login" in paths
            assert "/register" in paths
            assert "/dashboard" in paths
            assert "/logout" in paths
            assert "post" in paths["/register"]

    asyncio.run(verify_docs())


def test_registration_creates_user_and_rejects_invalid_or_duplicate_accounts(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'registration.db'}"
    engine = create_database_engine(database_url)
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(database_url)
    app = create_app(database_url, secret_key="test-secret")

    async def exercise_registration() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            register_page = await client.get("/register")
            assert register_page.status_code == 200
            token = re.search(r'name="csrf_token" value="([^"]+)"', register_page.text)
            assert token is not None
            csrf_token = token.group(1)

            invalid_csrf = await client.post(
                "/register",
                data={
                    "email": "reader@example.test",
                    "password": "a-long-test-password",
                    "password_confirmation": "a-long-test-password",
                    "csrf_token": "invalid",
                },
            )
            assert invalid_csrf.status_code == 403

            invalid_email = await client.post(
                "/register",
                data={
                    "email": "not-an-email",
                    "password": "a-long-test-password",
                    "password_confirmation": "a-long-test-password",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert "Inserire un indirizzo email valido." in invalid_email.text

            short_password = await client.post(
                "/register",
                data={
                    "email": "reader@example.test",
                    "password": "too-short",
                    "password_confirmation": "too-short",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert "La password deve contenere almeno 12 caratteri." in short_password.text

            mismatch = await client.post(
                "/register",
                data={
                    "email": "reader@example.test",
                    "password": "a-long-test-password",
                    "password_confirmation": "a-different-password",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert "Le password non coincidono." in mismatch.text

            response = await client.post(
                "/register",
                data={
                    "email": "Reader@Example.Test",
                    "password": "a-long-test-password",
                    "password_confirmation": "a-long-test-password",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert response.status_code == 200
            assert "Account creato. Ora puoi accedere." in response.text

            with session_factory() as session:
                user = session.scalar(select(User))
                assert user is not None
                assert user.email == "reader@example.test"
                assert verify_password("a-long-test-password", user.hashed_password) == (
                    True,
                    None,
                )

            duplicate = await client.post(
                "/register",
                data={
                    "email": "READER@example.test",
                    "password": "a-long-test-password",
                    "password_confirmation": "a-long-test-password",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert "Esiste già un account con questa email." in duplicate.text

    asyncio.run(exercise_registration())
    engine.dispose()


def test_login_protects_dashboard_and_logout(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = create_database_engine(database_url)
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(database_url)
    with session_factory() as session:
        session.add(
            User(
                email="reader@example.test",
                hashed_password=hash_password("a-long-test-password"),
                is_active=True,
            )
        )
        session.commit()

    app = create_app(database_url, secret_key="test-secret")

    async def exercise_authentication() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            assert (await client.get("/")).status_code == 303
            login_page = await client.get("/login")
            assert 'aria-label="Attiva tema scuro"' in login_page.text
            assert "/static/theme.js" in login_page.text
            theme_script = await client.get("/static/theme.js")
            assert theme_script.status_code == 200
            assert 'localStorage.setItem("sharobooks-theme", theme)' in theme_script.text
            token = re.search(r'name="csrf_token" value="([^"]+)"', login_page.text)
            assert token is not None

            response = await client.post(
                "/login",
                data={
                    "email": "reader@example.test",
                    "password": "a-long-test-password",
                    "csrf_token": token.group(1),
                },
                follow_redirects=True,
            )
            assert response.status_code == 200
            assert "reader@example.test" in response.text
            assert "Libri" in response.text

            logout_token = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
            assert logout_token is not None
            logout_response = await client.post(
                "/logout",
                data={"csrf_token": logout_token.group(1)},
            )
            assert logout_response.status_code == 303
            assert (await client.get("/dashboard")).status_code == 303

    asyncio.run(exercise_authentication())

    engine.dispose()


def test_author_crud_requires_auth_and_preserves_books(tmp_path) -> None:
    database_url = f"sqlite:///{tmp_path / 'authors.db'}"
    engine = create_database_engine(database_url)
    Base.metadata.create_all(engine)
    session_factory = create_session_factory(database_url)
    with session_factory() as session:
        session.add(
            User(
                email="reader@example.test",
                hashed_password=hash_password("a-long-test-password"),
                is_active=True,
            )
        )
        session.commit()

    app = create_app(database_url, secret_key="test-secret")

    async def exercise_author_crud() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            assert (await client.get("/authors")).status_code == 303
            login_page = await client.get("/login")
            login_csrf = re.search(r'name="csrf_token" value="([^"]+)"', login_page.text)
            assert login_csrf is not None
            await client.post(
                "/login",
                data={
                    "email": "reader@example.test",
                    "password": "a-long-test-password",
                    "csrf_token": login_csrf.group(1),
                },
            )

            dashboard = await client.get("/dashboard")
            csrf = re.search(r'name="csrf_token" value="([^"]+)"', dashboard.text)
            assert csrf is not None
            csrf_token = csrf.group(1)

            listing = await client.get("/authors")
            assert listing.status_code == 200
            assert "Non ci sono ancora autori" in listing.text
            assert (await client.get("/authors/new")).status_code == 200

            bad_csrf = await client.post(
                "/authors",
                data={
                    "first_name": "Ada",
                    "last_name": "Lovelace",
                    "csrf_token": "invalid",
                },
            )
            assert bad_csrf.status_code == 403

            created = await client.post(
                "/authors",
                data={
                    "first_name": " Ada ",
                    "last_name": "Lovelace",
                    "birth_date": "1815-12-10",
                    "birth_place": "Londra",
                    "death_date": "",
                    "death_place": "",
                    "nationality": "British",
                    "biography": "Mathematician",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert created.status_code == 200
            assert "Ada Lovelace" in created.text
            assert "Londra" in created.text
            with session_factory() as session:
                author = session.scalar(select(Author))
                assert author is not None
                author_id = author.id
                assert author.first_name == "Ada"
                assert author.birth_place == "Londra"
                assert author.nationality == "British"
                publisher = Publisher(name="Example Press")
                genre = Genre(description="Biography")
                book = Book(
                    title="A biography",
                    publication_year=2025,
                    page_count=100,
                    publisher=publisher,
                    genre=genre,
                    authors=[author],
                )
                session.add(book)
                session.commit()
                book_id = book.id

            edit_page = await client.get(f"/authors/{author_id}/edit")
            assert edit_page.status_code == 200
            assert 'value="Ada"' in edit_page.text
            assert 'value="Londra"' in edit_page.text
            updated = await client.post(
                f"/authors/{author_id}/edit",
                data={
                    "first_name": "Augusta",
                    "last_name": "Lovelace",
                    "birth_date": "1815-12-10",
                    "birth_place": "Londra, Regno Unito",
                    "death_date": "1852-11-27",
                    "death_place": "Marylebone",
                    "nationality": "British",
                    "biography": "Updated biography",
                    "csrf_token": csrf_token,
                },
                follow_redirects=True,
            )
            assert "Augusta Lovelace" in updated.text
            with session_factory() as session:
                updated_author = session.get(Author, author_id)
                assert updated_author is not None
                assert updated_author.birth_place == "Londra, Regno Unito"
                assert updated_author.death_place == "Marylebone"

            authors_page = await client.get("/authors")
            assert "Marylebone" in authors_page.text
            assert "Londra, Regno Unito" in authors_page.text
            assert "10/12/1815" in authors_page.text
            assert "27/11/1852" in authors_page.text
            assert authors_page.text.index("Luogo di nascita") < authors_page.text.index(
                "Data di nascita"
            ) < authors_page.text.index("Luogo di morte")
            assert "Confermi l’eliminazione di questo autore?" in authors_page.text

            search_by_first_name = await client.get("/authors", params={"q": "augusta"})
            assert "Augusta Lovelace" in search_by_first_name.text
            assert "name=\"q\"" in search_by_first_name.text

            search_by_last_name = await client.get("/authors", params={"q": "LOVELACE"})
            assert "Augusta Lovelace" in search_by_last_name.text

            search_by_full_name = await client.get(
                "/authors",
                params={"q": "augusta lovelace"},
            )
            assert "Augusta Lovelace" in search_by_full_name.text

            no_matches = await client.get("/authors", params={"q": "unknown author"})
            assert "Nessun autore trovato" in no_matches.text
            assert "Augusta Lovelace" not in no_matches.text

            deleted = await client.post(
                f"/authors/{author_id}/delete",
                data={"csrf_token": csrf_token},
            )
            assert deleted.status_code == 303
            assert deleted.headers["location"] == "/authors"
            with session_factory() as session:
                assert session.get(Author, author_id) is not None
                assert session.get(Book, book_id) is not None
                book = session.get(Book, book_id)
                assert book is not None
                book.authors.clear()
                session.commit()

            deleted_without_works = await client.post(
                f"/authors/{author_id}/delete",
                data={"csrf_token": csrf_token},
            )
            assert deleted_without_works.status_code == 303
            with session_factory() as session:
                assert session.get(Author, author_id) is None
                assert session.get(Book, book_id) is not None

    asyncio.run(exercise_author_crud())
    engine.dispose()
