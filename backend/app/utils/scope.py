"""Parse scope as data. Nothing in this module resolves a host or sends requests."""
import ipaddress
import re
from urllib.parse import urlsplit

DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
PATH = re.compile(r"/(?:[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?)?")


def exact_path(value: str) -> str:
    if len(value) > 512 or not PATH.fullmatch(value) or any(part in (".", "..") for part in value.split("/")):
        raise ValueError("Use a literal absolute path with unreserved ASCII characters")
    return value


def endpoint(value: str) -> tuple[str, str]:
    if not value.isascii() or any(ord(c) <= 32 or ord(c) == 127 or c in r"\?#%@" for c in value):
        raise ValueError("URL contains a forbidden delimiter or character")
    url = urlsplit(value)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise ValueError("An absolute HTTP(S) URL is required")
    # Match the complete authority, including any text after an IPv6 bracket.
    if not re.fullmatch(r"(?:\[[0-9a-fA-F:._]+\]|[a-zA-Z0-9.-]+)(?::[0-9]{1,5})?", url.netloc):
        raise ValueError("Invalid host or port")
    host = url.hostname.lower()
    if url.netloc.startswith("["):
        host = f"[{ipaddress.IPv6Address(host).compressed}]"
    else:
        labels = host.split(".")
        if len(host) > 253 or not all(DNS_LABEL.fullmatch(label) for label in labels):
            raise ValueError("Invalid DNS name")
        if re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]*)", labels[-1]):
            host = str(ipaddress.IPv4Address(host))
    port = url.port
    if port == 0:
        raise ValueError("Invalid port")
    default = 443 if url.scheme == "https" else 80
    authority = host if port in (None, default) else f"{host}:{port}"
    return f"{url.scheme}://{authority}", exact_path(url.path or "/")


def origin(value: str) -> str:
    base, path = endpoint(value)
    if path != "/":
        raise ValueError("Base URL must be an origin; list paths in the scope")
    return base
