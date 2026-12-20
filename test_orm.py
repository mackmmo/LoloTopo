from sqlalchemy import select, inspect

from app.database.connection import engine
from app.database.session import SessionLocal
from app.models.topo import Topo


def check_topos():
    with SessionLocal() as session:
        statement = select(Topo)
        topos = session.scalars(statement).all()

        print(f"Found {len(topos)} topos")

        for topo in topos:
            print(topo.topo_id, topo.name)


def check_mapping():
    inspector = inspect(engine)

    columns = inspector.get_columns(
        "topo", schema="topo"
    )

    database_columns = {
        column["name"] for column in columns
    }

    model_columns = set(Topo.__table__.columns.keys())

    print("Database columns:", len(database_columns))
    print("Model columns:", len(model_columns))
    print("Missing from model:", database_columns - model_columns)
    print("Missing from database:", model_columns - database_columns)


if __name__ == "__main__":
    check_topos()
    check_mapping()
    