from db.connection import connect


def test_connects_to_the_project_database():
    with connect() as conn:
        row = conn.execute("SELECT current_database()").fetchone()

    assert row == ("aggie_atlas",)
