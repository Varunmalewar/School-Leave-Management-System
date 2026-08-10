import pytest
from app.core.config import Settings
from pydantic import ValidationError


def test_example_jwt_secret_is_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY must be changed"):
        Settings(app_env="production", jwt_secret_key="change-this-before-production")
