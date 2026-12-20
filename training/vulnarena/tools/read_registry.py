"""Host-side metadata reader for an isolated local VulnArena deployment."""
import getpass
import http.client
import json
import os


def read_metadata(token):
    result = {}
    for key in ("info", "scenarios", "reset-status"):
        conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=5)
        try:
            conn.request("GET", "/integration/v1/" + key, headers={
                "Host": "vulnarena.localhost:8765", "Authorization": "Bearer " + token})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Lab returned HTTP {response.status} for {key}")
            result[key] = json.loads(response.read())
        finally:
            conn.close()
    return result


if __name__ == "__main__":
    token = os.environ.get("VULNARENA_READ_TOKEN") or getpass.getpass("Lab read token: ")
    print(json.dumps(read_metadata(token), indent=2))
