"""One small HTTP helper. It never follows redirects, so keys are never sent to an unexpected address."""
import requests


def get(url, params=None, headers=None, timeout=60):
    r = requests.get(url, params=params, headers=headers, timeout=timeout, allow_redirects=False)
    if r.status_code != 200:
        raise RuntimeError(f"{url.split('?')[0]} answered {r.status_code}")
    return r


def post(url, body, headers=None, timeout=180):
    r = requests.post(url, json=body, headers=headers, timeout=timeout, allow_redirects=False)
    if r.status_code != 200:
        raise RuntimeError(f"{url.split('?')[0]} answered {r.status_code}")
    return r
