from productivity_system.auth.password import (
    fake_verify,
    hash_password,
    verify_password,
)


def test_hash_then_verify_succeeds() -> None:
    h = hash_password("hunter2hunter2")
    assert verify_password("hunter2hunter2", h)


def test_verify_fails_for_wrong_password() -> None:
    h = hash_password("correct horse battery staple")
    assert not verify_password("incorrect", h)


def test_hash_is_unique_per_call() -> None:
    h1 = hash_password("samepw1234")
    h2 = hash_password("samepw1234")
    assert h1 != h2


def test_fake_verify_does_not_raise() -> None:
    fake_verify("anything")
