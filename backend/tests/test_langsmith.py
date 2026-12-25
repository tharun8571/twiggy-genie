from app.observability.langsmith_tracing import init_langsmith


def test_langsmith_disabled_returns_false_safely() -> None:
    # By default in .env / config, LANGSMITH_ENABLED is False
    assert init_langsmith() is False


def test_langsmith_google_adk_integration_importable() -> None:
    from langsmith.integrations.google_adk import configure_google_adk

    assert callable(configure_google_adk)
