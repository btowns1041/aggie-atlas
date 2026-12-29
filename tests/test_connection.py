from db.connection import connect


def test_connects_to_the_test_database_and_not_the_real_one():
    with connect() as conn:
        name, schema = conn.execute("SELECT current_database(), current_schema()").fetchone()

    assert "_test" in name
    assert schema.startswith("run_")
