import os

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from Design_pattern.sagas.models import Base


@pytest.fixture
def session_factory():
    url = os.environ.get("SAGA_TEST_MYSQL_URL")
    if url:
        parsed = make_url(url)
        if parsed.get_backend_name() != "mysql" or not (parsed.database or "").startswith("netpulse_saga_test_"):
            pytest.fail("SAGA_TEST_MYSQL_URL must point to a dedicated MySQL database named netpulse_saga_test_*")
        engine = create_engine(url)
        if inspect(engine).get_table_names():
            engine.dispose()
            pytest.fail("SAGA_TEST_MYSQL_URL must point to an empty disposable database")
    else:
        engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine, expire_on_commit=False)
    finally:
        if url:
            Base.metadata.drop_all(engine)
        engine.dispose()