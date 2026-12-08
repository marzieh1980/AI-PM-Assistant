import importlib
import gc
from pathlib import Path

import pytest

import storage


def _reload_storage():
    return importlib.reload(storage)


def test_cloud_register_and_login_use_tmp_database():
    test_db = Path("/tmp/aipm_data.db")
    test_db.unlink(missing_ok=True)

    with pytest.MonkeyPatch.context() as env:
        env.setenv("AIPM_PERSISTENCE", "true")
        env.setenv("STREAMLIT_CLOUD", "true")
        env.delenv("AIPM_DB_PATH", raising=False)
        module = _reload_storage()

        assert module.DB_PATH == "/tmp/aipm_data.db"
        assert module.PERSISTENCE is True

        module.init_db()
        with module._conn() as con:
            tables = {
                row["name"]
                for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }

        assert {"users", "user_settings", "chats", "messages", "uploaded_files", "prompts", "workflow_state"}.issubset(tables)

        registered = module.register_user("cloud-test-user", "cloud-test-password")
        assert registered is not None
        assert module.login_user("cloud-test-user", "cloud-test-password") == registered
        assert module.login_user("cloud-test-user", "wrong-password") is None

    # Force garbage collection before unlinking the database file
    gc.collect()
    try:
        test_db.unlink(missing_ok=True)
    except PermissionError:
        pass
    _reload_storage()


def test_local_register_and_login_keep_explicit_local_database(tmp_path):
    local_db = tmp_path / "local-aipm.db"

    with pytest.MonkeyPatch.context() as env:
        env.setenv("AIPM_PERSISTENCE", "true")
        env.setenv("AIPM_DB_PATH", str(local_db))
        env.delenv("STREAMLIT_CLOUD", raising=False)
        env.delenv("STREAMLIT_SHARING_MODE", raising=False)
        module = _reload_storage()

        assert module.DB_PATH == str(local_db)
        module.init_db()

        registered = module.register_user("local-test-user", "local-test-password")
        assert registered is not None
        assert module.login_user("local-test-user", "local-test-password") == registered
        assert module.login_user("local-test-user", "wrong-password") is None

    _reload_storage()
