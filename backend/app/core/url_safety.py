"""
URL safety & SSRF protection utilities for validating and fetching external image URLs.
Rejects non-HTTP(S) schemes, embedded credentials, localhost aliases, cloud metadata
endpoints, and private/link-local/reserved IP ranges before making outbound requests.
"""

import ipaddress
import logging
import socket
from typing import Optional
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

_BLOCKED_HOSTNAMES = frozenset({
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
})


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_image_url(url: str) -> str:
    """
    Validate that `url` is a public HTTP/HTTPS URL safe from SSRF.
    Raises ValueError if invalid or pointing to internal/private infrastructure.
    """
    if not url or not isinstance(url, str):
        raise ValueError("URL must be a non-empty string.")
    raw = url.strip()
    parsed = urlsplit(raw)
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials in image URL are not permitted.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("URL must contain a valid hostname.")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".localhost") or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError(f"Access to internal host '{host}' is forbidden.")

    # Direct IP literal check
    try:
        if _is_forbidden_ip(host):
            raise ValueError(f"Access to non-public IP '{host}' is forbidden.")
        return raw
    except ValueError as ve:
        # Distinguish "not an IP address" from our own "forbidden IP" ValueError
        if "forbidden" in str(ve):
            raise

    # Resolve DNS hostname and verify all A/AAAA records are public IPs
    try:
        addr_infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise ValueError(f"Could not resolve hostname '{host}': {e}") from e

    if not addr_infos:
        raise ValueError(f"No network addresses resolved for '{host}'.")

    for info in addr_infos:
        sockaddr = info[4]
        if sockaddr:
            resolved_ip = str(sockaddr[0]).split("%")[0]
            if _is_forbidden_ip(resolved_ip):
                raise ValueError(f"Hostname '{host}' resolves to a private or restricted IP address.")

    return raw


async def safe_fetch_image_bytes(url: str, timeout: float = 6.0, max_bytes: int = 10 * 1024 * 1024) -> bytes:
    """
    Fetch external image bytes safely after SSRF validation, disabling redirects
    to unvalidated targets and bounding response body size.
    """
    safe_url = validate_external_image_url(url)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        resp = await client.get(safe_url)
        if 300 <= resp.status_code < 400 and resp.headers.get("location"):
            redirect_url = validate_external_image_url(resp.headers["location"])
            resp = await client.get(redirect_url)
        resp.raise_for_status()
        if len(resp.content) > max_bytes:
            raise ValueError(f"Remote image exceeds maximum allowed size of {max_bytes} bytes.")
        return resp.content


def safe_fetch_image_bytes_sync(url: str, timeout: float = 10.0, max_bytes: int = 10 * 1024 * 1024) -> Optional[bytes]:
    """
    Synchronous variant of SSRF-safe external image fetching for background workers.
    """
    safe_url = validate_external_image_url(url)
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        resp = client.get(safe_url)
        if 300 <= resp.status_code < 400 and resp.headers.get("location"):
            redirect_url = validate_external_image_url(resp.headers["location"])
            resp = client.get(redirect_url)
        if resp.status_code != 200:
            return None
        if len(resp.content) > max_bytes:
            raise ValueError(f"Remote image exceeds maximum allowed size of {max_bytes} bytes.")
        return resp.content
