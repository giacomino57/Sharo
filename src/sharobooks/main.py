import secrets
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from sharobooks.config import settings
from sharobooks.database import SessionFactory, create_session_factory, get_session
from sharobooks.models import Author, Book, Magazine, User, book_authors
from sharobooks.security import hash_password, verify_password

TEMPLATES = Jinja2Templates(directory=Path(__file__).parent / "templates")


def create_app(
    database_url: str | None = None,
    secret_key: str | None = None,
) -> FastAPI:
    app = FastAPI(title="SharoBooks")
    app.state.session_factory = (
        create_session_factory(database_url) if database_url else SessionFactory
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=secret_key or settings.secret_key,
        session_cookie="sharobooks_session",
        same_site="lax",
        https_only=settings.environment == "production",
    )
    app.mount(
        "/static",
        StaticFiles(directory=Path(__file__).parent / "static"),
        name="static",
    )

    def render(request: Request, template: str, **context: object):
        context["csrf_token"] = csrf_token(request)
        context["message"] = request.session.pop("flash_message", None)
        return TEMPLATES.TemplateResponse(request, template, context)

    def current_user(request: Request, session: Session) -> User | None:
        user_id = request.session.get("user_id")
        if not isinstance(user_id, int):
            return None
        user = session.get(User, user_id)
        if user is None or not user.is_active:
            request.session.clear()
            return None
        return user

    def require_csrf(request: Request, token: str) -> None:
        expected = request.session.get("csrf_token")
        if not isinstance(expected, str) or not secrets.compare_digest(expected, token):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token CSRF non valido.")

    def authenticated_user(request: Request, session: Session) -> User | RedirectResponse:
        user = current_user(request, session)
        if user is None:
            return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
        return user

    def parse_author_date(value: str) -> date | None:
        value = value.strip()
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None

    @app.get("/")
    def index(request: Request, session: Annotated[Session, Depends(get_session)]):
        if current_user(request, session) is None:
            return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
        return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    @app.get("/login")
    def login_page(request: Request, session: Annotated[Session, Depends(get_session)]):
        if current_user(request, session) is not None:
            return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)
        return render(request, "auth/login.html", title="Accedi")

    @app.get("/register")
    def register_page(request: Request, session: Annotated[Session, Depends(get_session)]):
        if current_user(request, session) is not None:
            return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)
        return render(request, "auth/register.html", title="Registrati")

    @app.post("/register")
    def register(
        request: Request,
        session: Annotated[Session, Depends(get_session)],
        email: Annotated[str, Form()],
        password: Annotated[str, Form()],
        password_confirmation: Annotated[str, Form()],
        csrf_token: Annotated[str, Form()],
    ):
        require_csrf(request, csrf_token)
        normalized_email = email.strip().lower()
        local_part, separator, domain = normalized_email.rpartition("@")
        if (
            not separator
            or not local_part
            or not domain
            or "@" in local_part
            or any(character.isspace() for character in normalized_email)
            or len(normalized_email) > 254
        ):
            request.session["flash_message"] = "Inserire un indirizzo email valido."
            return RedirectResponse("/register", status_code=status.HTTP_303_SEE_OTHER)
        if len(password) < 12:
            request.session["flash_message"] = "La password deve contenere almeno 12 caratteri."
            return RedirectResponse("/register", status_code=status.HTTP_303_SEE_OTHER)
        if password != password_confirmation:
            request.session["flash_message"] = "Le password non coincidono."
            return RedirectResponse("/register", status_code=status.HTTP_303_SEE_OTHER)
        if session.scalar(select(User).where(func.lower(User.email) == normalized_email)):
            request.session["flash_message"] = "Esiste già un account con questa email."
            return RedirectResponse("/register", status_code=status.HTTP_303_SEE_OTHER)

        session.add(
            User(
                email=normalized_email,
                hashed_password=hash_password(password),
                is_active=True,
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            existing_user = session.scalar(
                select(User).where(func.lower(User.email) == normalized_email)
            )
            if existing_user is None:
                raise
            request.session["flash_message"] = "Esiste già un account con questa email."
            return RedirectResponse("/register", status_code=status.HTTP_303_SEE_OTHER)

        request.session["flash_message"] = "Account creato. Ora puoi accedere."
        return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)

    @app.post("/login")
    def login(
        request: Request,
        session: Annotated[Session, Depends(get_session)],
        email: Annotated[str, Form()],
        password: Annotated[str, Form()],
        csrf_token: Annotated[str, Form()],
    ):
        require_csrf(request, csrf_token)
        normalized_email = email.strip().lower()
        user = session.scalar(select(User).where(func.lower(User.email) == normalized_email))
        if user is None or not user.is_active:
            request.session["flash_message"] = "Email o password non corretti."
            return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)

        valid, replacement_hash = verify_password(password, user.hashed_password)
        if not valid:
            request.session["flash_message"] = "Email o password non corretti."
            return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)

        if replacement_hash is not None:
            user.hashed_password = replacement_hash
            session.commit()

        request.session.clear()
        request.session["user_id"] = user.id
        request.session["csrf_token"] = secrets.token_urlsafe(32)
        return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    @app.get("/dashboard")
    def dashboard(request: Request, session: Annotated[Session, Depends(get_session)]):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user

        counts = {
            "books": session.scalar(select(func.count()).select_from(Book)) or 0,
            "authors": session.scalar(select(func.count()).select_from(Author)) or 0,
            "magazines": session.scalar(select(func.count()).select_from(Magazine)) or 0,
        }
        return render(
            request,
            "dashboard/index.html",
            title="Biblioteca",
            user=user,
            counts=counts,
        )

    @app.get("/authors")
    def authors_list(
        request: Request,
        session: Annotated[Session, Depends(get_session)],
        q: str = "",
    ):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user
        search_term = q.strip()
        statement = select(Author)
        if search_term:
            term_filters = [
                or_(
                    func.lower(Author.first_name).contains(term.lower(), autoescape=True),
                    func.lower(Author.last_name).contains(term.lower(), autoescape=True),
                )
                for term in search_term.split()
            ]
            statement = statement.where(and_(*term_filters))
        authors = session.scalars(
            statement.order_by(Author.last_name, Author.first_name, Author.id)
        ).all()
        return render(
            request,
            "authors/list.html",
            title="Autori",
            user=user,
            authors=authors,
            search_term=search_term,
        )

    @app.get("/authors/new")
    def author_create_page(
        request: Request,
        session: Annotated[Session, Depends(get_session)],
    ):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user
        return render(
            request,
            "authors/form.html",
            title="Nuovo autore",
            user=user,
            author=None,
        )

    @app.post("/authors")
    def author_create(
        request: Request,
        session: Annotated[Session, Depends(get_session)],
        first_name: Annotated[str, Form()],
        last_name: Annotated[str, Form()],
        birth_date: Annotated[str, Form()] = "",
        birth_place: Annotated[str, Form()] = "",
        death_date: Annotated[str, Form()] = "",
        death_place: Annotated[str, Form()] = "",
        nationality: Annotated[str, Form()] = "",
        biography: Annotated[str, Form()] = "",
        csrf_token: Annotated[str, Form()] = "",
    ):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user
        require_csrf(request, csrf_token)
        first_name = first_name.strip()
        last_name = last_name.strip()
        parsed_birth_date = parse_author_date(birth_date)
        parsed_death_date = parse_author_date(death_date)
        if not first_name or not last_name:
            request.session["flash_message"] = "Nome e cognome sono obbligatori."
            return RedirectResponse("/authors/new", status_code=status.HTTP_303_SEE_OTHER)
        if (birth_date.strip() and parsed_birth_date is None) or (
            death_date.strip() and parsed_death_date is None
        ):
            request.session["flash_message"] = "Inserire date valide."
            return RedirectResponse("/authors/new", status_code=status.HTTP_303_SEE_OTHER)
        if (
            parsed_birth_date is not None
            and parsed_death_date is not None
            and parsed_birth_date > parsed_death_date
        ):
            request.session["flash_message"] = "La data di nascita deve precedere quella di morte."
            return RedirectResponse("/authors/new", status_code=status.HTTP_303_SEE_OTHER)

        session.add(
            Author(
                first_name=first_name,
                last_name=last_name,
                birth_date=parsed_birth_date,
                birth_place=birth_place.strip() or None,
                death_date=parsed_death_date,
                death_place=death_place.strip() or None,
                nationality=nationality.strip() or None,
                biography=biography.strip() or None,
            )
        )
        session.commit()
        request.session["flash_message"] = "Autore creato."
        return RedirectResponse("/authors", status_code=status.HTTP_303_SEE_OTHER)

    @app.get("/authors/{author_id}/edit")
    def author_edit_page(
        author_id: int,
        request: Request,
        session: Annotated[Session, Depends(get_session)],
    ):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user
        author = session.get(Author, author_id)
        if author is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Autore non trovato.")
        return render(
            request,
            "authors/form.html",
            title="Modifica autore",
            user=user,
            author=author,
        )

    @app.post("/authors/{author_id}/edit")
    def author_edit(
        author_id: int,
        request: Request,
        session: Annotated[Session, Depends(get_session)],
        first_name: Annotated[str, Form()],
        last_name: Annotated[str, Form()],
        birth_date: Annotated[str, Form()] = "",
        birth_place: Annotated[str, Form()] = "",
        death_date: Annotated[str, Form()] = "",
        death_place: Annotated[str, Form()] = "",
        nationality: Annotated[str, Form()] = "",
        biography: Annotated[str, Form()] = "",
        csrf_token: Annotated[str, Form()] = "",
    ):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user
        require_csrf(request, csrf_token)
        author = session.get(Author, author_id)
        if author is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Autore non trovato.")
        first_name = first_name.strip()
        last_name = last_name.strip()
        parsed_birth_date = parse_author_date(birth_date)
        parsed_death_date = parse_author_date(death_date)
        if not first_name or not last_name:
            request.session["flash_message"] = "Nome e cognome sono obbligatori."
            return RedirectResponse(
                f"/authors/{author_id}/edit",
                status_code=status.HTTP_303_SEE_OTHER,
            )
        if (birth_date.strip() and parsed_birth_date is None) or (
            death_date.strip() and parsed_death_date is None
        ):
            request.session["flash_message"] = "Inserire date valide."
            return RedirectResponse(
                f"/authors/{author_id}/edit",
                status_code=status.HTTP_303_SEE_OTHER,
            )
        if (
            parsed_birth_date is not None
            and parsed_death_date is not None
            and parsed_birth_date > parsed_death_date
        ):
            request.session["flash_message"] = "La data di nascita deve precedere quella di morte."
            return RedirectResponse(
                f"/authors/{author_id}/edit",
                status_code=status.HTTP_303_SEE_OTHER,
            )

        author.first_name = first_name
        author.last_name = last_name
        author.birth_date = parsed_birth_date
        author.birth_place = birth_place.strip() or None
        author.death_date = parsed_death_date
        author.death_place = death_place.strip() or None
        author.nationality = nationality.strip() or None
        author.biography = biography.strip() or None
        session.commit()
        request.session["flash_message"] = "Autore aggiornato."
        return RedirectResponse("/authors", status_code=status.HTTP_303_SEE_OTHER)

    @app.post("/authors/{author_id}/delete")
    def author_delete(
        author_id: int,
        request: Request,
        session: Annotated[Session, Depends(get_session)],
        csrf_token: Annotated[str, Form()],
    ):
        user = authenticated_user(request, session)
        if isinstance(user, RedirectResponse):
            return user
        require_csrf(request, csrf_token)
        has_books = exists().where(book_authors.c.Autore_Id == author_id)
        result = session.execute(
            delete(Author)
            .where(Author.id == author_id, ~has_books)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount == 0:
            if session.get(Author, author_id) is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Autore non trovato.",
                )
            request.session["flash_message"] = (
                "Impossibile eliminare l'autore: è collegato a una o più opere."
            )
            return RedirectResponse("/authors", status_code=status.HTTP_303_SEE_OTHER)
        session.commit()
        request.session["flash_message"] = "Autore eliminato."
        return RedirectResponse("/authors", status_code=status.HTTP_303_SEE_OTHER)

    @app.post("/logout")
    def logout(
        request: Request,
        csrf_token: Annotated[str, Form()],
    ):
        require_csrf(request, csrf_token)
        request.session.clear()
        return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)

    return app


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


app = create_app()
