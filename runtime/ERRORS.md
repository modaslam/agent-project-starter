# Safe provider diagnostics

The terminal status remains PROVIDER_ERROR for compatibility. Its optional error object now contains a stable code, retryable hint, HTTP status, and a sanitized provider request ID where available. Raw exception messages, bodies, API keys, and URLs are not copied into results, checkpoints, or logs by this classifier.

Example:

```json
{
  "status": "PROVIDER_ERROR",
  "error": {
    "code": "RATE_LIMITED",
    "retryable": true,
    "http_status": 429,
    "request_id": null
  }
}
```

| Code | Meaning | Transient hint |
| --- | --- | --- |
| AUTHENTICATION | HTTP 401 | No |
| PERMISSION_DENIED | HTTP 403 | No |
| RATE_LIMITED | HTTP 429 without a recognized quota code | Yes |
| QUOTA_EXCEEDED | Recognized quota/billing error code | No |
| TIMEOUT | Socket timeout or HTTP 408 | Yes |
| CONNECTION_ERROR | Transport connection failure | Yes |
| INVALID_REQUEST | Other client/request HTTP error | No |
| NOT_FOUND | HTTP 404 | No |
| REQUEST_TOO_LARGE | HTTP 413 | No |
| PROVIDER_UNAVAILABLE | HTTP 5xx, including overload | Yes |
| INVALID_RESPONSE | Invalid JSON/envelope or malformed wire content | No |
| REDIRECT_REJECTED | HTTP redirect blocked | No |
| UNKNOWN | Unclassified adapter error | No |

A hint is not permission to replay a request, a guarantee that retry will succeed, or a reason to ignore budgets. Automatic retries remain OFF. Some billing/spend restrictions share HTTP codes with request/rate errors; classification uses recognized machine codes and does not interpret arbitrary error-message text.

Only bounded error-body JSON is inspected for a small recognized code set; the message is discarded. Request IDs must match the expected req_ identifier shape; other values are omitted. Provider request IDs are diagnostic references, not user/session identifiers. Observability may record the allowlisted error code but never the raw failure text.

Official references: https://developers.openai.com/api/docs/guides/error-codes and https://platform.claude.com/docs/en/api/errors . Classification is offline-tested; live-provider acceptance is still pending.
