from types import SimpleNamespace
import pytest
from core.auth.service import hash_password, verify_password
from core.agents.budget import BudgetExceeded, BudgetLimits, reserve_generation
from infrastructure.database.test_guard import validated_test_database_url


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://factory_os_tester@127.0.0.1/factory_os",
    "postgresql+psycopg://postgres@127.0.0.1/factory_os_test",
    "sqlite:///factory_os_test",
    "postgresql+psycopg://factory_os_tester@localhost/factory_os_test?dbname=factory_os",
])
def test_reject_unsafe_database(url):
    with pytest.raises(RuntimeError):
        validated_test_database_url(url)


def test_test_url_never_falls_back(monkeypatch):
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres@localhost/factory_os")
    with pytest.raises(RuntimeError):
        validated_test_database_url()


def test_password_storage_salted():
    encoded = hash_password("a-long-password")
    assert encoded != hash_password("a-long-password")
    assert verify_password("a-long-password", encoded)
    assert not verify_password("bad-password", encoded)


def test_cumulative_budget_reservation():
    task = SimpleNamespace(iterations=0, elapsed_seconds=0, cumulative_prompt_tokens=3,
                           cumulative_completion_tokens=4, reserved_tokens=0)
    limits = BudgetLimits(max_tokens_per_task=20, max_prompt_tokens=10, max_completion_tokens=10)
    estimate, cap = reserve_generation(task, limits, "abc")
    assert task.reserved_tokens == estimate + cap
    with pytest.raises(BudgetExceeded):
        reserve_generation(task, limits, "abc")
