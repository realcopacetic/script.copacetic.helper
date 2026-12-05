# Comments removed or rewritten: `resources/lib/apis/cache.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L19:
  ```
  # seconds a queued call waits for its slot before giving up
  ```
  → removed
- L22:
  ```
  # TheIntroDB's 429 for one film or episode: its wait holds that key, not the queue
  ```
  → rewritten: A 429 for one film or episode holds only that key, not TheIntroDB's queue.
- L24:
  ```
  # A queue's slot is read and taken (or a 429's hold moves it on) under one lock: the
  # service's Asides threads share each queue
  ```
  → rewritten: The service's Asides threads share each queue, so a slot is read and taken under one lock.
- L27:
  ```
  # cache_only holds it: answers come from the cache alone. Per thread, as a new one
  # starts with the default: one thread's hold leaves the service's others online
  ```
  → rewritten: Per thread, so one thread's cache-only hold leaves the service's others online.
- L45:
  ```
  # while_live holds a look-up's live test: per thread, as _offline is
  ```
  → removed
- L64:
  ```
  # busy_unanswered holds the keys cached left unasked meanwhile: per thread, as _offline
  # is; None while not held
  ```
  → removed
- L97:
  ```
  # A failed request, or an answer of another shape than the fetch expects
  ```
  → rewritten: An answer of an unexpected shape fails as a request does.

## cached

- L146:
  ```
  # Kodi's exit or a look-up since stopped: None under busy_unanswered,
  # not noted, so its caller stops rather than asking again
  ```
  → rewritten: On exit or a stopped look-up, return None unnoted so the caller stops rather than asks again.
- L149:
  ```
  # a 429's hold meanwhile: asked again once it passes
  ```
  → rewritten: A 429 hold began meanwhile: the key is asked again once it passes.
- L152:
  ```
  # another plugin call fetched it while this one waited
  ```
  → rewritten: Another plugin call fetched it while this one waited.
- L157:
  ```
  # an answer of another shape
  ```
  → removed
- L160:
  ```
  # the one failure the user can fix
  ```
  → removed
- L164:
  ```
  # Slots other calls reserved past the hold stay theirs, and a longer hold
  # an earlier 429 set stands: neither moves back
  ```
  → rewritten: Never move back slots other calls reserved past the hold, nor a longer earlier hold.
- L171:
  ```
  # A racing call's fresh answer stands; its failure row holds the same stale
  # read as this call's payload, so that one is simply stored again
  ```
  → rewritten: A racing call's fresh answer stands; its failure row would hold the same stale payload.
- L175:
  ```
  # The queue holds this key with the rest: no row, so a call waiting the queue
  # out asks again once it frees, not a row that outlives the slot
  ```
  → rewritten: Store no row while the queue is held, so a call waiting it out asks again once it frees.
- L179:
  ```
  # keeps a stale answer, else a negative one
  ```
  → removed

## Asides

- L207:
  ```
  """
      Fetches for served calls, on threads of their own: one per key while it is queued
      or running, its askers told when it brings news or is dropped, its followers when
      it ends. At most `workers` daemon threads, which end with the queue: a dead
      network queues, holds no exit.
      """
  ```
  → docstring: Fetches for served calls, each on a daemon thread, at most `workers`: one fetch per key while queued or running; askers hear of news or a drop, followers of any end. A dead network queues fetches rather than holding Kodi's exit.

## __init__

- L226:
  ```
  # key → (its askers, the answer they were served meanwhile)
  ```
  → rewritten: Key to its askers and the answer they were served meanwhile.
- L227:
  ```
  # key → the askers told when it ends, news or not
  ```
  → rewritten: Key to the askers told when its fetch ends, news or not.
- L228:
  ```
  # key → the askers told when it answers, news or not
  ```
  → rewritten: Key to the masked askers told on any answer.

## _drain

- L281:
  ```
  # anything _turn's own tries miss: the worker goes on
  ```
  → removed

## _turn

- L285:
  ```
  """
          One key's fetch, skipped once no asker's arrival is still current (the service
          stopping ends them all); then its askers, told once on news or when none
          wanted it any more, which owes them their lists (serve.py's again), a current
          masked one on any answer too, and its followers, told whatever came.
  
          :param key: What to fetch.
          """
  ```
  → docstring: One key's fetch, skipped when no asker is still current. Askers are told on news or when none wanted it any more (owing them their lists), a current masked one on any answer, and followers whatever came.
- L295:
  ```
  # the skip and its drop in one hold: none joins between
  ```
  → rewritten: Skip and drop in one hold, so no asker joins in between.
- L302:
  ```
  # its own thread: nothing above it would log
  ```
  → rewritten: This is the worker's own thread, so nothing above would log it.
- L305:
  ```
  # a later ask of the key, after this, queues its own fetch
  ```
  → rewritten: Popped after the fetch, so a later ask of the key queues a fetch of its own.
- L309:
  ```
  # News; or none for want of a current asker: each records its list as owed, and
  # its arrival's next ring serves it, asking again (a current one failing isn't)
  ```
  → rewritten: No answer counts as news when no asker was current: each then owes its list and asks again.
- L314:
  ```
  # No news, answered: a masked asker's re-serve clears its mask, asking nothing
  # (the answer is kept fresh), so its list's pending never outlasts the fetch
  ```
  → rewritten: An unchanged answer still clears a masked asker's mask, so its list never stays pending.
- L321:
  ```
  # one asker's error: the others are still told
  ```
  → rewritten: One asker's error must not stop the others being told.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 30) — rewritten

```python
# The service's Asides threads share each queue,
# so a slot is read and taken under one lock.
```

### cached (line 148) — rewritten

```python
                # On exit or a stopped look-up, return None unnoted
                # so the caller stops rather than asks again.
```

### cached (line 168) — rewritten

```python
            # Never move back slots other calls reserved
            # past the hold, nor a longer earlier hold.
```

### cached (line 175) — rewritten

```python
        # A racing call's fresh answer stands; its
        # failure row would hold the same stale payload.
```

### cached (line 179) — rewritten

```python
        # Store no row while the queue is held, so a
        # call waiting it out asks again once it frees.
```

### Asides._turn (line 313) — rewritten

```python
                # Popped after the fetch, so a later ask
                # of the key queues a fetch of its own.
```

### Asides._turn (line 318) — rewritten

```python
        # No answer counts as news when no asker was
        # current: each then owes its list and asks again.
```

### Asides._turn (line 323) — rewritten

```python
        # An unchanged answer still clears a masked
        # asker's mask, so its list never stays pending.
```
