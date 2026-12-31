import json
import os
import urllib.error
import urllib.request


PROFILE_API_BASE_URL = (
    "http://localhost:4000"
    if os.environ.get("DEV")
    else "https://profile-api.savvyaisolution.com"
)


class ProfileApiError(RuntimeError):
    pass


def _post(path, body=None, profile_key=None):
    headers = {"Accept": "application/json"}
    request_body = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        request_body = json.dumps(body).encode("utf-8")
    if profile_key is not None:
        headers["Authorization"] = profile_key

    request = urllib.request.Request(
        f"{PROFILE_API_BASE_URL.rstrip('/')}/{path.lstrip('/')}",
        data=request_body,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response_body = response.read()
    except urllib.error.HTTPError as error:
        response_body = error.read().decode("utf-8", errors="replace")
        try:
            error_data = json.loads(response_body)
        except json.JSONDecodeError:
            error_data = {}
        message = error_data.get("message") if isinstance(error_data, dict) else None
        raise ProfileApiError(
            message or f"Profile API returned HTTP {error.code}"
        ) from error
    except urllib.error.URLError as error:
        raise ProfileApiError(f"Could not reach the Profile API: {error.reason}") from error
    except (TimeoutError, OSError) as error:
        raise ProfileApiError(f"Could not reach the Profile API: {error}") from error

    try:
        result = json.loads(response_body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ProfileApiError("Profile API returned invalid JSON") from error
    if not isinstance(result, dict):
        raise ProfileApiError("Profile API returned an invalid response")
    if result.get("ok") is not True:
        raise ProfileApiError(result.get("message") or "Profile API request failed")

    profile = result.get("data")
    if not isinstance(profile, dict):
        raise ProfileApiError("Profile API response did not include profile data")
    return profile


def sign_in(email, password):
    return _post("/signin", body={"email": email, "password": password})


def get_profile(profile_key):
    if not profile_key or "\r" in profile_key or "\n" in profile_key:
        raise ProfileApiError("Enter a valid profile key")
    return _post("/me", profile_key=profile_key)


def validate_profile(profile):
    if not isinstance(profile, dict):
        raise ProfileApiError("Profile API returned invalid profile data")
    required_fields = ("firstname", "lastname", "email")
    missing = [
        field for field in required_fields
        if not isinstance(profile.get(field), str) or not profile[field].strip()
    ]
    if missing:
        raise ProfileApiError(
            "Profile API response is missing: " + ", ".join(missing)
        )
    return profile
