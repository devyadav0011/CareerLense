import pytest
from app.config import Config, database_url
from app import create_app


def test_vercel_requires_persistent_database_in_production(monkeypatch):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    with pytest.raises(RuntimeError, match='DATABASE_URL'):
        database_url(True, 'production', True)
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///:memory:')
    with pytest.raises(RuntimeError, match='PostgreSQL'):
        database_url(True, 'production', False)
    monkeypatch.setenv('DATABASE_URL', 'postgres://local/careerlense?sslmode=require')
    assert database_url(True, 'production', False).drivername == 'postgresql+psycopg'


def test_resume_survives_instance_change_and_can_be_cleared(tmp_path, sample_resume_data):
    class DatabaseSessionConfig(Config):
        TESTING = True
        SECRET_KEY = 'synthetic-only'
        USE_DATABASE_SESSIONS = True
        SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(tmp_path / 'shared.db')
        UPLOAD_FOLDER = str(tmp_path / 'uploads')
    client = create_app(DatabaseSessionConfig).test_client()
    assert client.post('/api/builder/save', json=sample_resume_data).status_code == 200
    assert client.get('/api/resume/current').headers['Cache-Control'] == 'private, no-store'
    cookie = client.get_cookie('session')
    other = create_app(DatabaseSessionConfig).test_client()
    other.set_cookie('session', cookie.value)
    assert other.get('/api/resume/current').json['resume']['structured_data'] == sample_resume_data
    assert other.delete('/api/resume/current').status_code == 200
    assert client.get('/api/resume/current').json['resume'] is None
