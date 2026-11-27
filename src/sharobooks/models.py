from datetime import date, datetime
from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, Table, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


book_authors = Table(
    "LibriAutori",
    Base.metadata,
    Column("Libro_Id", ForeignKey("Libri.Id", ondelete="CASCADE"), primary_key=True),
    Column("Autore_Id", ForeignKey("Autori.Id", ondelete="CASCADE"), primary_key=True),
    Column("Ordine", Integer, nullable=False, default=1),
)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_users_id", "id"),
        Index("ix_users_email", "email", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    hashed_password: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Author(Base):
    __tablename__ = "Autori"
    __table_args__ = (Index("IX_Autori_Nome_Cognome", "Nome", "Cognome"),)

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column("Nome", Text, nullable=False)
    last_name: Mapped[str] = mapped_column("Cognome", Text, nullable=False)
    birth_date: Mapped[date | None] = mapped_column("DataNascita", Date)
    birth_place: Mapped[str | None] = mapped_column("LuogoNascita", Text)
    death_date: Mapped[date | None] = mapped_column("DataMorte", Date)
    death_place: Mapped[str | None] = mapped_column("LuogoMorte", Text)
    nationality: Mapped[str | None] = mapped_column("Nazionalita", Text)
    biography: Mapped[str | None] = mapped_column("Biografia", Text)
    books: Mapped[list["Book"]] = relationship(
        secondary=book_authors,
        back_populates="authors",
    )


class Publisher(Base):
    __tablename__ = "Editori"
    __table_args__ = (Index("ix_Editori_Denominazione", "Denominazione"),)

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    name: Mapped[str] = mapped_column("Denominazione", Text, nullable=False)
    city: Mapped[str | None] = mapped_column("Citta", Text)
    country: Mapped[str | None] = mapped_column("Paese", Text)
    website: Mapped[str | None] = mapped_column("SitoWeb", Text)
    email: Mapped[str | None] = mapped_column("Email", Text)
    books: Mapped[list["Book"]] = relationship(back_populates="publisher")


class Genre(Base):
    __tablename__ = "Generi"

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    description: Mapped[str] = mapped_column("Descrizione", Text, nullable=False, unique=True)
    books: Mapped[list["Book"]] = relationship(back_populates="genre")


class Subject(Base):
    __tablename__ = "Soggetti"

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    name: Mapped[str] = mapped_column("Denominazione", Text, nullable=False)
    books: Mapped[list["Book"]] = relationship(back_populates="subject")


class CDDCode(Base):
    __tablename__ = "CodificheCDD"

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    code: Mapped[str] = mapped_column("Codice", Text, nullable=False)
    description: Mapped[str] = mapped_column("Descrizione", Text, nullable=False)
    classification: Mapped[str | None] = mapped_column("Classe", Text)
    books: Mapped[list["Book"]] = relationship(back_populates="cdd_code")


class Book(Base):
    __tablename__ = "Libri"
    __table_args__ = (
        Index("ix_Libri_Titolo", "Titolo"),
        Index("IX_Libri_Editore_Id", "Editore_Id"),
        Index("IX_Libri_Genere_Id", "Genere_Id"),
        Index("IX_Libri_Soggetto_Id", "Soggetto_Id"),
        Index("IX_Libri_CodificaCDD_Id", "CodificaCDD_Id"),
    )

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    title: Mapped[str] = mapped_column("Titolo", Text, nullable=False)
    isbn: Mapped[str | None] = mapped_column("ISBN", Text, unique=True)
    publication_year: Mapped[int] = mapped_column("AnnoPubblicazione", Integer, nullable=False)
    page_count: Mapped[int] = mapped_column("NumeroPagine", Integer, nullable=False)
    language: Mapped[str | None] = mapped_column("Lingua", Text)
    date_added: Mapped[datetime] = mapped_column(
        "DataInserimento",
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    publisher_id: Mapped[int] = mapped_column(
        "Editore_Id",
        ForeignKey("Editori.Id", ondelete="RESTRICT"),
        nullable=False,
    )
    genre_id: Mapped[int] = mapped_column(
        "Genere_Id",
        ForeignKey("Generi.Id", ondelete="RESTRICT"),
        nullable=False,
    )
    subject_id: Mapped[int | None] = mapped_column(
        "Soggetto_Id",
        ForeignKey("Soggetti.Id", ondelete="SET NULL"),
    )
    cdd_code_id: Mapped[int | None] = mapped_column(
        "CodificaCDD_Id",
        ForeignKey("CodificheCDD.Id", ondelete="SET NULL"),
    )
    publisher: Mapped[Publisher] = relationship(back_populates="books")
    genre: Mapped[Genre] = relationship(back_populates="books")
    subject: Mapped[Subject | None] = relationship(back_populates="books")
    cdd_code: Mapped[CDDCode | None] = relationship(back_populates="books")
    authors: Mapped[list[Author]] = relationship(
        secondary=book_authors,
        back_populates="books",
    )


class Magazine(Base):
    __tablename__ = "Riviste"

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True)
    title: Mapped[str] = mapped_column("Titolo", Text, nullable=False)
    issn: Mapped[str | None] = mapped_column("ISSN", Text)
    issue_number: Mapped[str | None] = mapped_column("NumeroFascicolo", Text)
    publication_year: Mapped[int | None] = mapped_column("AnnoPubblicazione", Integer)
    language: Mapped[str | None] = mapped_column("Lingua", Text)
    date_added: Mapped[datetime] = mapped_column(
        "DataInserimento",
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
