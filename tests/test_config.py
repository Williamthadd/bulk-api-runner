from sqlalchemy.engine import make_url

from app import config


def test_database_url_from_docker_settings(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql+pymysql://ignored:x@127.0.0.1:3307/other")
    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_PORT", "3306")
    monkeypatch.setenv("MYSQL_USER", "runner")
    monkeypatch.setenv("MYSQL_PASSWORD", "p@ss/w#rd:%")
    monkeypatch.setenv("MYSQL_DATABASE", "bulk_runner")
    u = make_url(config._database_url())
    assert (u.username, u.password, u.host, u.port, u.database) == ("runner", "p@ss/w#rd:%", "db", 3306, "bulk_runner")
    assert u.query == {"charset": "utf8mb4"}


def test_database_url_and_host_defaults(monkeypatch):
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.delenv("APP_BIND_HOST", raising=False)
    monkeypatch.setenv("DATABASE_URL", " mysql+pymysql://u:p@127.0.0.1:3307/bulk_runner ")
    s = config.Settings()
    assert s.database_url == "mysql+pymysql://u:p@127.0.0.1:3307/bulk_runner"
    assert s.host == "127.0.0.1"
    monkeypatch.setenv("APP_BIND_HOST", "0.0.0.0")
    assert config.Settings().host == "0.0.0.0"
