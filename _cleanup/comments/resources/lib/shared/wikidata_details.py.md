# Comments removed or rewritten: `resources/lib/shared/wikidata_details.py`

Copied verbatim by cleanup batch H8; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L32:
  ```
  # A film's or show's TMDb id property; IMDb's (P345) is the fallback for both
  ```
  → rewritten: Wikidata's TMDb id properties; IMDb's (P345) is the fallback for both.
- L34:
  ```
  # The ids a linked film or show is found by in the library, named as Kodi's uniqueid
  ```
  → rewritten: Wikidata id properties as Kodi's uniqueid names them, to find a linked film or show.
- L40:
  ```
  # Written works a story is based on, as instance of (P31), form of creative work
  # (P7937) or genre (P136) names them, and their word on screen. Novels are mostly a
  # literary work with the form novel (Dune, Slow Horses); games, toys, characters and
  # films are out
  ```
  → rewritten: Written works a story is based on (P31, P7937 or P136) and their word on screen; literary work (Q7725634), written work (Q47461344) and the series show plainly.
- L45:
  ```
  # a genre: American Prometheus is a written work
  ```
  → rewritten: A genre, so American Prometheus counts as a written work.
- L52:
  ```
  # literary work
  ```
  → removed
- L53:
  ```
  # written work
  ```
  → removed
- L57:
  ```
  # comic book series
  ```
  → removed
- L59:
  ```
  # manga series
  ```
  → removed
- L62:
  ```
  # Kept details' cache kind, raised when a look-up gains a value (2: filming places,
  # awards, N260): an OLDER kind's are read as stale, and dropped once new ones are kept
  ```
  → rewritten: Cache kind, raised when a look-up gains a value; OLDER kinds read as stale.
- L66:
  ```
  # an artist's labels and instruments named, the rest counted (+N)
  ```
  → removed
- L67:
  ```
  # periods and subjects labelled, Wikidata's first: some don't show
  ```
  → rewritten: More periods and subjects labelled than shown, as some are filtered out.
- L68:
  ```
  # chips at most
  ```
  → removed
- L69:
  ```
  # Times by their label, finer first, each with the years it spans: a year (1940), a
  # decade (1940s), a century (20th century, 20. century, XX century)
  ```
  → removed
- L76:
  ```
  # a year or decade this close to the release year is its own time: not shown
  ```
  → rewritten: Years: a period this close to the release year is its own time, so not shown.
- L77:
  ```
  # Words a universe's name is matched without (Despicable Me universe, … Collection)
  ```
  → removed
- L79:
  ```
  # The story band's columns, as drawn
  ```
  → removed
- L89:
  ```
  # The story band's cuts, in turn, while it overflows: a column to so many chips
  ```
  → removed
- L101:
  ```
  # a Biography band column's chips at most
  ```
  → removed
- L102:
  ```
  # an artist's members or memberships labelled for its Biography line
  ```
  → removed
- L103:
  ```
  # An award category's family, its name up to that word before " for ": Primetime
  # Emmy Award for Outstanding Drama Series is a Primetime Emmy Award
  ```
  → removed
- L106:
  ```
  # Awards labelled, Wikidata's first: one family's categories often lead, so BIO
  # families are reached where they exist (labels kept one by one, 50 a request)
  ```
  → rewritten: More awards than shown, as one family's categories often lead; labels go 50 a request.
- L109:
  ```
  # A Biography line's and band's statements on an artist's item, and the labels asked
  ```
  → removed
- L116:
  ```
  # The Biography and About tabs' bands by kind: their columns as drawn, then their cuts
  # in turn while one overflows, as the story band's (the last column first, then chips)
  ```
  → rewritten: Each kind's band: its columns as the skin draws them, then its overflow cuts in turn.
- L134:
  ```
  # the band columns naming artists
  ```
  → removed

## properties

- L171:
  ```
  # details kept before instruments were looked up have none
  ```
  → rewritten: Details kept before instruments were looked up have none.
- L179:
  ```
  # Created by, as its show's
  ```
  → removed
- L185:
  ```
  # details kept before creators were looked up have none
  ```
  → rewritten: Details kept before creators were looked up have none.

## _time

- L390:
  ```
  # a century: never its release's own time
  ```
  → rewritten: A century is never its release's own time.

## _video

- L431:
  ```
  # only shows serve
  ```
  → removed
- L443:
  ```
  # labels
  ```
  → removed

## _artist

- L479:
  ```
  # A group's formation, else a person's birth
  ```
  → rewritten: A group's formation, else a person's birth.
- L493:
  ```
  # an unlabelled one counts
  ```
  → rewritten: An unlabelled label is left out of the names, so it counts in more.
- L494:
  ```
  # for their MusicBrainz ids
  ```
  → removed
- L503:
  ```
  # a library artist's match (story_info): each labelled influence's
  ```
  → rewritten: story_info matches library artists by these.
- L509:
  ```
  # more than were asked: a line of them reads as cut short (joined)
  ```
  → rewritten: More than were asked, so joined reads the line as cut short.

## (module)

- L542:
  ```
  # Each kind's look-up, given the request asker and the key's ids
  ```
  → removed

## ask

- L585:
  ```
  # not kept: the look-up read no further
  ```
  → rewritten: Not kept, so the look-up read no further.

## answer

- L606:
  ```
  # unasked: a skip or 429 answers None, not a stale answer, its key noted; an exit
  # or a stopped look-up, None unnoted
  ```
  → rewritten: busy_unanswered notes a skip's or 429's key; an exit or stop answers None unnoted.
- L615:
  ```
  # refused, failed, timed out, or an exit or stop
  ```
  → rewritten: Refused, failed, timed out, exited or stopped: no retry.
- L617:
  ```
  # a 429 held the queue meanwhile
  ```
  → rewritten: A 429 held the queue meanwhile.

## details

- L637:
  ```
  # tested again after each queue wait
  ```
  → removed
- L641:
  ```
  # stopped: a stale answer keeps no details
  ```
  → rewritten: A look-up stopped meanwhile keeps no details, as its answer may be stale.
- L646:
  ```
  # an older helper's row goes: it outlives a new empty one, read once that's pruned
  ```
  → rewritten: An older row would outlive a new empty one and be read once that is pruned.

## (module)

- L683:
  ```
  # Details looked up for served calls, one request at a time as the queue asks; before
  # each request the setting is still on and an asker still current
  ```
  → rewritten: Look-ups for served calls, one request at a time; each rechecks setting and asker.
