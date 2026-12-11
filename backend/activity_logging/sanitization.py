import re


_REDACTED = "[REDACTED]"
_OMITTED = "[OMITTED]"
_SENSITIVE_KEY = re.compile(
    r"api[_-]?key|(?:^|[_-])(?:api|access|refresh|auth|bearer|private)"
    r"[_-]token$|(?:^|[_-])token$|password|secret|credential|"
    r"authorization|private[_-]?key",
    re.IGNORECASE
)
_PRIVATE_REASONING_KEY = re.compile(
    r"chain[_-]?of[_-]?thought|reasoning|thought|prompt",
    re.IGNORECASE
)
_SENSITIVE_TEXT = re.compile(
    r"(?i)\b(api[_-]?key|token|password|secret|credential|"
    r"authorization)\b(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_BEARER_TOKEN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")


def sanitize_log_data(value):
    if isinstance(value, dict):
        sanitized = {}

        for key, item in value.items():
            key_text = str(key)

            if _PRIVATE_REASONING_KEY.search(key_text):
                sanitized[key_text] = _OMITTED
            elif _SENSITIVE_KEY.search(key_text):
                sanitized[key_text] = _REDACTED
            else:
                sanitized[key_text] = sanitize_log_data(item)

        return sanitized

    if isinstance(value, (list, tuple)):
        return [sanitize_log_data(item) for item in value]

    if isinstance(value, str):
        sanitized = _SENSITIVE_TEXT.sub(
            lambda match: f"{match.group(1)}{match.group(2)}{_REDACTED}",
            value
        )
        return _BEARER_TOKEN.sub("Bearer " + _REDACTED, sanitized)

    return value
