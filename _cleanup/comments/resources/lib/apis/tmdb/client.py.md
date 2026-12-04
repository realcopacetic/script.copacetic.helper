# Comments removed or rewritten: `resources/lib/apis/tmdb/client.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## fetch_tmdb_fields

- L105:
  ```
  # images in the user's language, then language-less
  ```
  → removed

## __init__

- L133:
  ```
  # JWT → v4 read token
  ```
  → rewritten: A JWT is a v4 read access token; anything else is a v3 API key.

## get_json

- L149:
  ```
  # v4 read access token as a Bearer header
  ```
  → removed
- L151:
  ```
  # v3 API key as a query parameter; get_json never logs the query
  ```
  → rewritten: get_json never logs the query, so the key stays out of the log.
