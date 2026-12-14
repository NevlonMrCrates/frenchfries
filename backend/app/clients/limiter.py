"""Request limiter. Not implemented.

Search defaults to 30 requests per minute. Fetch defaults to 150 URLs per minute.
Honour Retry-After on HTTP 429. On HTTP 402, stop paid calls and report it.
"""
