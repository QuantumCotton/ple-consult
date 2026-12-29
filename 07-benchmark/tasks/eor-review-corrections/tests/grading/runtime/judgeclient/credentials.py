from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class CredentialPool:
    proxy_base: str
    proxy_key: str

    @classmethod
    def judge_pool_from_env(cls) -> "CredentialPool":
        base = os.environ.get("LITELLM_PROXY_API_BASE", "").strip()
        key = os.environ.get("LITELLM_PROXY_API_KEY", "").strip()
        if not base or not key:
            raise RuntimeError("judge proxy credentials are unavailable")
        return cls(proxy_base=base, proxy_key=key)
