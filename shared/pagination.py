"""Shared pagination helpers for list endpoints (Sprint 6).

Provides consistent parsing, validation and response envelope for
paginated list endpoints across all microservices.
"""

from __future__ import annotations

from fastapi import HTTPException


DEFAULT_LIMIT = 50
MAX_LIMIT = 200
MIN_LIMIT = 1
MIN_OFFSET = 0


def parse_pagination(limit_raw=None, offset_raw=None) -> tuple[int, int]:
    """Parse and validate limit/offset from raw query string values."""
    if limit_raw is None or (isinstance(limit_raw, str) and not limit_raw.strip()):
        limit = DEFAULT_LIMIT
    else:
        try:
            limit = int(str(limit_raw).strip())
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Query parameter 'limit' must be an integer",
            )
        if limit < MIN_LIMIT or limit > MAX_LIMIT:
            raise HTTPException(
                status_code=400,
                detail=f"Query parameter 'limit' must be between {MIN_LIMIT} and {MAX_LIMIT}",
            )

    if offset_raw is None or (isinstance(offset_raw, str) and not offset_raw.strip()):
        offset = MIN_OFFSET
    else:
        try:
            offset = int(str(offset_raw).strip())
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Query parameter 'offset' must be an integer",
            )
        if offset < MIN_OFFSET:
            raise HTTPException(
                status_code=400,
                detail="Query parameter 'offset' must be >= 0",
            )

    return limit, offset


def build_paginated_response(rows, total: int, limit: int, offset: int) -> dict:
    """Build the standard paginated response envelope."""
    return {
        "data": rows,
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": total,
            "has_more": offset + len(rows) < total,
        },
    }