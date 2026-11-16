"""Sign GitHub App assertions and bind OAuth PKCE to the initiating browser.

RSA operations use the existing cryptography library. This module only constructs
fixed App assertions; it is not a general JWT parser or authentication framework.
"""

import base64
import hashlib
import json
from time import time
from uuid import UUID

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from config.v1.github_config import GitHubConfig
from utils.v1.errors import ConflictError


def encoded(data: bytes) -> str:
    """Return unpadded URL-safe base64 for JWT and PKCE fields."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def pkce_verifier(cookie: str, flow_id: UUID) -> str:
    """Derive a verifier without persisting the browser secret or verifier."""
    return encoded(hashlib.sha256(f"{cookie}:{flow_id}".encode()).digest())


def app_jwt(settings: GitHubConfig) -> str:
    """Sign a short-lived RS256 App assertion, allowing clock drift."""
    try:
        key = serialization.load_pem_private_key(
            settings.GITHUB_PRIVATE_KEY_PATH.read_bytes(), password=None
        )
        if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
            raise ValueError("Invalid RSA key")
        now = int(time())
        header = encoded(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        claims = encoded(
            json.dumps(
                {
                    "iat": now - 60,
                    "exp": now + 540,
                    "iss": settings.GITHUB_CLIENT_ID,
                }
            ).encode()
        )
        message = f"{header}.{claims}"
        signature = key.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{message}.{encoded(signature)}"
    except (OSError, ValueError, TypeError, AttributeError) as from_error:
        raise ConflictError(
            "GitHub App signing credentials are unavailable."
        ) from from_error
