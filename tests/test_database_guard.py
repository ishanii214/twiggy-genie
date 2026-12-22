from database_guard import is_same_database

LIVE = "postgresql://owner:one@ep-live.example.com/neondb?sslmode=require"


def test_same_database_is_detected_despite_different_login_and_options():
    assert is_same_database(LIVE, "postgresql://other:two@ep-live.example.com:5432/neondb")


def test_different_host_is_a_different_database():
    assert not is_same_database(LIVE, LIVE.replace("ep-live", "ep-test"))
