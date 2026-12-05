# Comments removed or rewritten: `resources/lib/apis/http.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L17:
  ```
  # bytes read of an answer; a longer one is cut short
  ```
  → removed
- L18:
  ```
  # bytes a file may have: a picture at 3840 wide is 2 to 10 MB
  ```
  → rewritten: Room for a 3840-wide picture, which runs 2 to 10 MB.

## _error_code

- L41:
  ```
  # unreadable, not JSON, or not an object
  ```
  → removed

## get_json

- L73:
  ```
  # cut short: bad JSON
  ```
  → rewritten: A body cut short at MAX_BODY fails here as bad JSON.

## _read

- L115:
  ```
  # Here, not at the top: every plugin call imports this module through apis/cache,
  # and these bring in ssl and email (about 30 ms), which only a request needs
  ```
  → rewritten: Imported here, not at the top: they pull in ssl and email (about 30 ms), which only a request needs.
- L126:
  ```
  # its Content-Length not all read: cut off, or too long
  ```
  → rewritten: Content-Length not all read: the body was cut off or too long.
- L129:
  ```
  # before OSError: it is one
  ```
  → rewritten: HTTPError is an OSError, so it is caught first.
- L134:
  ```
  # URLError, timeout; a malformed URL; a body cut short (IncompleteRead too)
  ```
  → removed

## R2 (re-cut)

Line numbers from main `9c2c995`.

### _read (line 122) — rewritten

```python
    # Imported here, not at the top: they pull in ssl and
    # email (about 30 ms), which only a request needs.
```
