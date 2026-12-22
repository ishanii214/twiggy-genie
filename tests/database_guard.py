from app.db import connection_options


def _target(database_url: str) -> tuple:
    url, _ = connection_options(database_url)
    return url.host, url.port or 5432, url.database


def is_same_database(first_url: str, second_url: str) -> bool:
    """Compare where two URLs point, ignoring user, password and options."""
    return _target(first_url) == _target(second_url)
