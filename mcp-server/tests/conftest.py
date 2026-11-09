from productivity_system_mcp.config import Settings

TOKEN = "pst_test-token-value"


def build_settings(backend_url: str = "http://backend.test", **overrides: object) -> Settings:
    values: dict[str, object] = {
        "mcp_backend_url": backend_url,
        "mcp_backend_api_token": TOKEN,
        "mcp_allowed_hosts": "mcp-server:8000",
        "mcp_backend_timeout_seconds": 5,
        **overrides,
    }
    return Settings.model_validate(values)
