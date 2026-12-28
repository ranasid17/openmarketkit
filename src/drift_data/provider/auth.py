"""Explicit, runtime-only credential resolution. No shell evaluation."""
from dataclasses import dataclass, field
import os
from pathlib import Path

from .errors import FailureCode, ProviderError

_KEY_NAMES = ("MASSIVE_API_KEY", "POLYGON_API_KEY")  # Preferred name, then deprecated alias.

@dataclass(frozen=True, repr=False)
class Credential:
    _value: str = field(repr=False)

    def __post_init__(self):
        if not isinstance(self._value, str) or not 8 <= len(self._value) <= 512 or any(not 33 <= ord(c) <= 126 for c in self._value):
            raise ProviderError(FailureCode.CREDENTIAL)

    def __repr__(self):
        return "Credential(<redacted>)"

    def header(self):
        return "Bearer " + self._value

def resolve_credential(*, environ=None, credentials_file=None):
    environment = os.environ if environ is None else environ
    for name in _KEY_NAMES:
        if name in environment:
            # Presence selects the credential, even if validation then fails.
            return Credential(environment[name])
    file_value = None
    failed = False
    if credentials_file is not None:
        try:
            with Path(credentials_file).open("rb") as stream:
                data = stream.read(65537)
            if len(data) > 65536:
                failed = True
            else:
                for line in data.decode("utf-8").splitlines():
                    name, separator, value = line.partition("=")
                    if name.strip() in _KEY_NAMES:
                        if not separator or file_value is not None:  # Reject duplicate or mixed assignments.
                            raise ProviderError(FailureCode.CREDENTIAL)
                        value = value.strip()
                        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                            value = value[1:-1]
                        file_value = value
        except (OSError, ValueError, UnicodeError):
            failed = True
    if failed or file_value is None:
        raise ProviderError(FailureCode.CREDENTIAL)
    return Credential(file_value)
