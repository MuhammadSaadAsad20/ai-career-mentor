import pytest
from pydantic import ValidationError

from app.config import Settings
from tests.databases import migrate, require_test_database


def test_other_databases_are_rejected_without_revealing_the_url():
    with pytest.raises(ValidationError, match="must start with postgresql") as error:
        Settings(database_url="sqlite:///user:hunter2@career_mentor.db")
    assert "hunter2" not in str(error.value)


@pytest.mark.parametrize("name", ["career_mentor", "postgres", "test_data", ""])
def test_tests_refuse_a_database_that_is_not_for_tests(name):
    url = f"postgresql+psycopg://nobody@127.0.0.1:1/{name}"
    with pytest.raises(RuntimeError, match="Refusing"):
        require_test_database(url)
    with pytest.raises(RuntimeError, match="Refusing"):
        migrate(url, "head")
