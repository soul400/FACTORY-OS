"""Fail closed before connecting tests to any non-test database."""
import os
from sqlalchemy.engine import make_url
from sqlalchemy import text


def validated_test_database_url(raw: str | None = None) -> str:
    value = raw if raw is not None else os.environ.get("TEST_DATABASE_URL")
    if not value:
        raise RuntimeError("TEST_DATABASE_URL is required for integration tests")
    url = make_url(value)
    if (url.get_backend_name() != "postgresql" or url.database != "factory_os_test"
            or url.username != "factory_os_tester"):
        raise RuntimeError("Tests require PostgreSQL database factory_os_test and role factory_os_tester")
    if url.host not in {"127.0.0.1", "localhost", "::1"} and os.getenv("CI", "").lower() != "true":
        raise RuntimeError("Test database must be local unless CI=true")
    if url.query:
        raise RuntimeError("Test connection URL must not override validated connection parameters")
    return value


def assert_test_connection(connection):
    """Validate actual server identity and role, before test migrations or cleanup."""
    name, role = connection.execute(text("select current_database(), current_user")).one()
    if (name, role) != ("factory_os_test", "factory_os_tester"):
        raise RuntimeError("Server verified database/role mismatch")
    privileged = connection.execute(text(
        "select rolsuper or rolcreatedb or rolcreaterole from pg_roles where rolname=current_user"
    )).scalar_one()
    if privileged:
        raise RuntimeError("Test role must not have administrative privileges")
    production = connection.execute(text("select datname from pg_database where datname='factory_os'")).scalar_one_or_none()
    if production and connection.execute(text(
        "select has_database_privilege(current_user, 'factory_os', 'CONNECT')"
    )).scalar_one():
        raise RuntimeError("Test role has CONNECT privilege on factory_os")
