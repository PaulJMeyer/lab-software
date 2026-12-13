"""Minimal HTTP helper for public bioinformatics APIs (standard library only)."""
import json
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "lab-software/0.1 (+https://github.com/PaulJMeyer/lab-software)"
TIMEOUT_SECONDS = 60


class RemoteError(RuntimeError):
    """Raised when a remote database can't be reached or returns an error."""


def get_text(url: str, params: dict | None = None, accept: str = "text/plain") -> str:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise RemoteError(f"{e.code} {e.reason} from {url.split('?')[0]}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise RemoteError(f"Could not reach {url.split('?')[0]}: {e}") from e


def get_json(url: str, params: dict | None = None):
    return json.loads(get_text(url, params, accept="application/json"))
