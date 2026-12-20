"""Run with python test_orm.py from the LoloTopo repository root."""

from sqlalchemy import inspect, select, text

from app.database.session import SessionLocal
from app.models import Topo, TopoImage, TopoRoute, TopoSubarea, TopoElement, ElementRoute


def check_mapping(session, inspector, model):
    table = model.__table__
    schema = table.schema
    name = table.name
    if not inspector.has_table(name, schema=schema):
        return [f"{table.fullname} is missing or inaccessible"]

    columns = inspector.get_columns(name, schema=schema)
    actual = {column["name"]: column for column in columns}
    expected = {column.name: column for column in table.columns}
    errors = []

    for key in sorted(actual.keys() - expected.keys()):
        errors.append(f"{table.fullname}.{key} is missing from the model")
    for key in sorted(expected.keys() - actual.keys()):
        errors.append(f"{table.fullname}.{key} is missing from PostgreSQL")

    dialect = session.get_bind().dialect
    for key in sorted(actual.keys() & expected.keys()):
        db_type = actual[key]["type"].compile(dialect=dialect)
        model_type = expected[key].type.compile(dialect=dialect)
        if db_type != model_type:
            errors.append(f"{table.fullname}.{key}: DB {db_type}, model {model_type}")
        if actual[key]["nullable"] != expected[key].nullable:
            errors.append(f"{table.fullname}.{key}: nullability differs")

    db_pk = inspector.get_pk_constraint(name, schema=schema)["constrained_columns"]
    model_pk = [column.name for column in table.primary_key.columns]
    if db_pk != model_pk:
        errors.append(f"{table.fullname}: DB key {db_pk}, model key {model_pk}")

    if not errors:
        session.scalars(select(model).limit(1)).first()
        print(f"PASS {table.fullname} - {len(columns)} columns and ORM query")
    return errors


def check_relationship(inspector):
    errors = []
    image = Topo.image.property
    parent = TopoImage.topo.property
    if (image.uselist or parent.uselist
            or image.mapper.class_ is not TopoImage or parent.mapper.class_ is not Topo
            or image.back_populates != "topo" or parent.back_populates != "image"):
        errors.append("Expected reciprocal scalar relationships Topo.image and TopoImage.topo")

    if list(TopoImage.__table__.primary_key.columns.keys()) != ["topo_id"]:
        errors.append("TopoImage must use topo_id as its sole primary key")
    keys = inspector.get_foreign_keys("topo_image", schema="topo")
    if not any(
        fk["constrained_columns"] == ["topo_id"]
        and fk["referred_schema"] == "topo"
        and fk["referred_table"] == "topo"
        and fk["referred_columns"] == ["topo_id"]
        and fk.get("options", {}).get("ondelete") == "CASCADE"
        for fk in keys
    ):
        errors.append("Expected topo_image.topo_id to reference topo.topo_id ON DELETE CASCADE")
    if not errors:
        print("PASS one-to-one mapping and PostgreSQL foreign key")
    return errors

def check_foreign_keys(inspector, model):
    table = model.__table__

    db_keys = inspector.get_foreign_keys(
        table.name,
        schema=table.schema
    )

    actual = {
        (
            tuple(fk["constrained_columns"]),
            fk["referred_schema"],
            fk["referred_table"],
            tuple(fk["referred_columns"]),
            fk.get("options", {}).get("ondelete")
        )
        for fk in db_keys
    }

    expected = {
        (
            tuple(fk.column_keys),
            fk.referred_table.schema,
            fk.referred_table.name,
            tuple(element.column.name for element in fk.elements),
            fk.ondelete
        )
        for fk in table.foreign_key_constraints
    }

    if actual != expected:
        return [
            f"{table.fullname} foreign keys differ",
            f"Database only: {actual - expected}",
            f"Model only: {expected - actual}"
        ]

    print(f"PASS {table.fullname} - {len(actual)} foreign keys")
    return []

def main():
    with SessionLocal() as session:
        session.execute(text("SET TRANSACTION READ ONLY"))
        if session.scalar(text("SELECT current_database()")) != "topo_db":
            raise SystemExit("Expected a connection to topo_db")
        inspector = inspect(session.connection())
        errors = []
        for model in (Topo, TopoImage, TopoRoute, TopoSubarea, TopoElement, ElementRoute):
            errors.extend(check_mapping(session, inspector, model))
        if not errors:
            errors.extend(check_relationship(inspector))
            errors.extend(check_foreign_keys(inspector, ElementRoute))
        if errors:
            raise SystemExit("\n".join(errors))



if __name__ == "__main__":
    main()
