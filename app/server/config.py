import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # Set in Databricks Apps (app.yaml). Locally, leave unset to use PGPASSWORD,
    # or set it with DATABRICKS_CONFIG_PROFILE to mint tokens with your CLI login.
    endpoint_name: str | None
    hold_minutes: int
    pool_max_size: int

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            endpoint_name=os.environ.get("ENDPOINT_NAME") or None,
            hold_minutes=int(os.environ.get("HOLD_MINUTES", "15")),
            pool_max_size=int(os.environ.get("DB_POOL_MAX_SIZE", "10")),
        )
