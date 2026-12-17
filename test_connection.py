from sqlalchemy import text

from app.database.connection import engine


def check_connection():
    with engine.connect() as connection:

        result = connection.execute(
            text("""
                SELECT
                    current_database(),
                    current_user,
                    current_schema();
            """)
        )

        database, user, schema = result.one()

        print("Database connection successful!")
        print(f"Database: {database}")
        print(f"User: {user}")
        print(f"Schema: {schema}")


if __name__ == "__main__":
    check_connection()
    