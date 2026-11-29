"""Shared types and error translation for feature routers."""

import sqlite3
from contextlib import AbstractContextManager, contextmanager
from typing import Iterator, Protocol

from fastapi import HTTPException, Request

from ..management import ManagementError


class TokenGuard(Protocol):
    def __call__(self, request: Request, *, mutation: bool = False) -> None: ...


@contextmanager
def local_access(lock: AbstractContextManager[object], error_detail: str) -> Iterator[None]:
    try:
        with lock:
            yield
    except ManagementError:
        raise
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        raise HTTPException(status_code=409, detail=error_detail) from None
