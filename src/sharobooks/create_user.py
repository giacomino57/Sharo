import getpass
import sys

from sqlalchemy import func, select

from sharobooks.database import SessionFactory
from sharobooks.models import User
from sharobooks.security import hash_password


def main() -> int:
    email = input("Email: ").strip().lower()
    if not email or "@" not in email:
        print("Inserire un indirizzo email valido.", file=sys.stderr)
        return 1

    password = getpass.getpass("Password (minimo 12 caratteri): ")
    confirmation = getpass.getpass("Ripeti la password: ")
    if len(password) < 12:
        print("La password deve contenere almeno 12 caratteri.", file=sys.stderr)
        return 1
    if password != confirmation:
        print("Le password non coincidono.", file=sys.stderr)
        return 1

    with SessionFactory() as session:
        existing_user = session.scalar(
            select(User).where(func.lower(User.email) == email)
        )
        if existing_user is not None:
            print("Esiste già un account con questa email.", file=sys.stderr)
            return 1
        session.add(User(email=email, hashed_password=hash_password(password), is_active=True))
        session.commit()

    print("Account creato.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

