# Comments removed or rewritten: `resources/lib/service/serve.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L3:
  ```
  """
  Served focus calls: the skin rings when an item comes to rest or a selection changes,
  naming the lists to fill and the hidden label (probe) holding each one's params, and
  the warm service fills them in turn, each a list with no <content>, in the active
  window or a dialog the ring names; a family an artwork row names slides for turns on
  that list, a slide a beat, and an ongoing handler's line types on a thread of its own.
  The skin's ring: resources/docs/service/serve.md.
  """
  ```
  → module docstring rewritten
- L35:
  ```
  # NotifyAll(script.copacetic.helper,serve?lists=<list>:<probe>.…&mark=<Home property>
  # &is=<its value>[&wait=<ms>][&window=<dialog>.…][&item=<container>][&echo=<text>]);
  # bare, the skin's net: a probe on top no longer reads as its list's Property(params)
  ```
  → removed
- L39:
  ```
  # the window's load ring, without its is: the service's start
  ```
  → removed
- L40:
  ```
  # a dialog's (window=), while it is still open
  ```
  → removed
- L41:
  ```
  # a plugin URL's, before its query
  ```
  → removed
- L42:
  ```
  # a probe's "not yet" and "nothing for this item"
  ```
  → removed
- L43:
  ```
  # seconds between looks while a dialog covers the window or a probe waits
  ```
  → removed
- L44:
  ```
  # Seconds a probe may say wait before it counts as none: a backstop, so a rail that
  # never lands isn't looked at for ever; one landing later leaves none, the net serves it
  ```
  → rewritten: Seconds a probe may say wait before it counts as none, so a lost rail isn't watched forever.
- L47:
  ```
  # A family's slide shows for the register's dwell it replaces, 4.8 s pause and 0.2 s
  # fade, made LEAD seconds before its beat: its params as late as they can be
  ```
  → rewritten: A slide shows for the dwell it replaces (4.8 s pause, 0.2 s fade), made LEAD s early.
- L51:
  ```
  # A row's fit (row_texts): the seconds its bind may take to reach the list, and between
  # looks; Kodi binds on its next frame
  ```
  → rewritten: A row fit's bind timeout and poll, in seconds; Kodi binds on its next frame.
- L202:
  ```
  # Every bind's token by (window, list), the newest only; a window's last fit; a list's
  # last fit's (params, current, item, token), so a re-serve of the same keeps its token
  ```
  → removed
- L208:
  ```
  # A run's own tokens: a counter, after a prefix no earlier run of the service shares
  ```
  → rewritten: A run's own tokens: a counter after a prefix no earlier service run shares.
- L210:
  ```
  # Measures numbered as they read the labels; a list's last written (bind, number,
  # token, row_short, item)
  ```
  → removed

## Request

- L76:
  ```
  # seconds a newer ring may come first: a move's settle
  ```
  → removed
- L77:
  ```
  # The dialogs its lists are in; none: the active window
  ```
  → rewritten: The dialogs its lists are in; empty means the active window.
- L79:
  ```
  # the container whose item a bind names, read at the serve
  ```
  → removed
- L80:
  ```
  # bound back as Property(echo)
  ```
  → removed

## Turn

- L124:
  ```
  # the artwork list whose bind handed it
  ```
  → removed
- L125:
  ```
  # the slides list and its probe; empty for none
  ```
  → removed

## _Fit

- L196:
  ```
  # that list's bind token: the fit stands while it is the list's latest
  ```
  → removed
- L197:
  ```
  # the row_fit it writes: the item's, kept over a re-serve of the same
  ```
  → removed
- L198:
  ```
  # the probe's params
  ```
  → removed
- L199:
  ```
  # what it measures: its probe text, is and item
  ```
  → removed

## _fit

- L228:
  ```
  # what it writes: None until measured
  ```
  → removed
- L229:
  ```
  # its number once it reads the labels: a later read is fresher
  ```
  → removed
- L231:
  ```
  # its own bind lands too
  ```
  → removed
- L239:
  ```
  # bound again: that bind measures its own
  ```
  → removed
- L241:
  ```
  # covered (a menu reads instead), or left
  ```
  → removed
- L252:
  ```
  # a failure, numbered or not
  ```
  → removed
- L254:
  ```
  # The latest bind only, and of its measures the last to read: an older thread
  # never writes over a newer (a failure's 0 never over a measure)
  ```
  → rewritten: Only the latest bind's last-read measure writes, never an older thread's.
- L258:
  ```
  # A failure keeps a written token's measure; one never written fails open
  # on the row's own bind only, or takes the same item's last measure (a late
  # answer's); a refit's leaves it to that measure, still to write
  ```
  → rewritten: A failure keeps a written measure, else fails open on its own bind or takes the last.
- L267:
  ```
  # last: row_short is its now
  ```
  → rewritten: Last, so row_short is current when row_fit changes.

## Server.__init__

- L313:
  ```
  # again's test and ring, against the listener's ring
  ```
  → rewritten: Guards again's test and ring against the listener's ring.
- L314:
  ```
  # when the newest request arrived, for the log
  ```
  → removed
- L315:
  ```
  # Where each arrival is kept (_key) → its last arrival, oldest first: a window's
  # one, a dialog's one per mark (its own item and its rails both stand)
  ```
  → removed
- L318:
  ```
  # the window the newest arrival was served in
  ```
  → removed
- L319:
  ```
  # where an arrival is kept → it, once served whole
  ```
  → removed
- L320:
  ```
  # The running serve's place and its lists not yet started (None: none runs),
  # and by place the lists late answers asked again: served once the worker is free
  ```
  → removed
- L323:
  ```
  # a request is waiting, or being served: the net is let be
  ```
  → removed
- L324:
  ```
  # the net rang: the window on top's arrivals again
  ```
  → removed
- L325:
  ```
  # (window id, list) → the probe text its handler stopped on
  ```
  → removed
- L326:
  ```
  # (window id, list) → the arrival a late answer was refused for
  ```
  → removed
- L327:
  ```
  # window id → the list its ongoing handler serves (the line)
  ```
  → removed
- L328:
  ```
  # (window id, handler) → the list it last served
  ```
  → removed
- L329:
  ```
  # binds so far: a net serve that adds none quiets its window
  ```
  → removed
- L330:
  ```
  # Window id → its probes' texts when a net bound nothing: let be till one moves
  ```
  → removed
- L332:
  ```
  # the family last handed, and news
  ```
  → removed
- L333:
  ```
  # (window id, artwork list) → its last bind's turn, for a repeat
  ```
  → removed

## Server.again

- L360:
  ```
  # A newer ring has it: the arrival's next ring serves it
  ```
  → rewritten: A newer ring has it: the arrival's next ring serves it.
- L365:
  ```
  # The line follows: a late answer can change its label (a tagline)
  ```
  → rewritten: The line follows, as a late answer can change its label (a tagline).
- L367:
  ```
  # the serve in hand's
  ```
  → removed
- L370:
  ```
  # a repeat or the net would read them as held
  ```
  → removed
- L374:
  ```
  # else once the worker is free
  ```
  → removed

## Server.current

- L390:
  ```
  # A ring heard, not yet served, naming the list (none: its window's lists)
  ```
  → removed

## Server._keep

- L455:
  ```
  # Late answers not yet served: a new arrival serves its lists afresh, the
  # same one rung again (the info tabs' return) owes them
  ```
  → rewritten: Unserved late answers: a new arrival serves afresh; the same one rung again owes them.

## Server._ring

- L559:
  ```
  # an again rung, not yet taken
  ```
  → removed
- L562:
  ```
  # a ring: the net may heal what it binds
  ```
  → removed

## Server._listen

- L568:
  ```
  # once it hears: a load after this rings it
  ```
  → rewritten: Once it hears, so a load after this rings it.

## Server._load

- L599:
  ```
  # closed since its load
  ```
  → removed

## Server._work

- L614:
  ```
  # before the clear: a net ring in between is let be
  ```
  → rewritten: Before the clear, so a net ring in between is let be.
- L615:
  ```
  # clear and take in one hold: a ring between finds rung set
  ```
  → rewritten: Clear and take in one hold, so a ring between finds rung set.
- L620:
  ```
  # the window on top's arrivals, as they were, newest first
  ```
  → removed
- L627:
  ```
  # before the serve: what it answers
  ```
  → rewritten: Before the serve: what it answers.
- L629:
  ```
  # no probe has changed since a net found nothing to bind
  ```
  → removed
- L630:
  ```
  # A move's settle (not an again's: it keeps its arrival's wait)
  ```
  → removed
- L633:
  ```
  # still moving: the next ring starts the wait again
  ```
  → removed
- L639:
  ```
  # a ring since has the window
  ```
  → removed
- L641:
  ```
  # one bad item costs one serve (service-caches finding 1)
  ```
  → rewritten: One bad item costs one serve.
- L645:
  ```
  # a serve stopped short has none ahead either
  ```
  → removed
- L646:
  ```
  # Nothing it can bind: till a probe moves, if none moved during the serve
  ```
  → removed
- L649:
  ```
  # a ring since has the window
  ```
  → removed

## Server._serve

- L677:
  ```
  # its late answers current again (a dialog closed with no ring)
  ```
  → removed
- L679:
  ```
  # an again or the net serves a kept arrival
  ```
  → removed
- L682:
  ```
  # lists that already held their answer
  ```
  → removed
- L688:
  ```
  # not mounted in this window
  ```
  → removed
- L691:
  ```
  # a line types on past its answer
  ```
  → removed
- L692:
  ```
  # An again always serves, a line only once it no longer stands
  ```
  → removed
- L697:
  ```
  # It holds its family too: turned again if its turn ended meanwhile
  # (a ring of a dialog over it), kept if it still turns
  ```
  → removed
- L705:
  ```
  # its handler stopped on this text: the net lets it be
  ```
  → removed
- L709:
  ```
  # A late answer came while the line waited (a tagline): those
  # lists first, once the serve ends, then the line once
  ```
  → rewritten: A late answer came while the line waited: its lists first, then the line.
- L715:
  ```
  # beside the probe: the item it was read for
  ```
  → removed
- L717:
  ```
  # A line types on past its serve: only the service's stop ends it here,
  # its lease (the skin's scroll at a move) and guard do the rest
  ```
  → rewritten: A line outlives its serve: only the service's stop ends it here.
- L735:
  ```
  # a move came: a ring follows
  ```
  → removed
- L737:
  ```
  # Its guard or reads met a dialog (a menu, or one that flashed
  # by): nothing rings after it, so the probe is read again on top
  ```
  → rewritten: Its guard or reads met a dialog and nothing rings after: read again on top.
- L742:
  ```
  # Stopped twice on this text: the net lets it be, and goes on to
  # the lists after it, for which no ring follows
  ```
  → removed
- L748:
  ```
  # A started line binds under a dialog too: its item holds no reads
  ```
  → rewritten: A started line binds under a dialog too, as its item holds no reads.
- L750:
  ```
  # A late answer: an again, or one owed to this arrival's next ring
  ```
  → removed
- L764:
  ```
  # a late answer can change a measured row
  ```
  → removed
- L768:
  ```
  # its probes moved on
  ```
  → removed
- L773:
  ```
  # <list>:<probe>
  ```
  → rewritten: Format: <list>:<probe>.
- L798:
  ```
  # Its arrival served whole (an again's or the net's too): its next again
  # serves only the lists asked
  ```
  → removed

## Server._answers

- L817:
  ```
  # The first item, which the bind marks: a list on screen may be scrolled
  ```
  → rewritten: The first item, which the bind marks, as a list on screen may be scrolled.

## Server._window

- L842:
  ```
  # closed
  ```
  → removed
- L844:
  ```
  # a newer ring: rung stays set for the worker
  ```
  → removed

## Server._item

- L859:
  ```
  # no visit: a kept item matches
  ```
  → removed

## Server._turn

- L895:
  ```
  # from the first wait read: time under a dialog doesn't count
  ```
  → rewritten: From the first wait read; time under a dialog doesn't count.
- L900:
  ```
  # read under a dialog that opened meanwhile: wait it out
  ```
  → rewritten: Read under a dialog that opened meanwhile: wait it out.
- L910:
  ```
  # left, or the dialog closed
  ```
  → removed
- L912:
  ```
  # a newer ring: rung stays set for the worker
  ```
  → removed

## Server._handle

- L947:
  ```
  # Here, not at the top: the service loads without the plugin stack
  ```
  → rewritten: Imported here, as the service loads without the plugin stack.

## Server._rotate

- L1003:
  ```
  # one bad slide costs its family's turn
  ```
  → rewritten: One bad slide costs its family's turn.
- L1005:
  ```
  # From the last beat or a late bind, so a slow slide never bunches
  # the next ones
  ```
  → rewritten: From the last beat or a late bind, so a slow slide never bunches the rest.
- L1015:
  ```
  # Asked after the read on top, which can wait out a frame (the GUI
  # lock) in which a move lands
  ```
  → rewritten: Asked after the read on top, which can wait out a frame in which a move lands.
- L1023:
  ```
  # a dialog answered the read: no slide this beat
  ```
  → removed
- L1025:
  ```
  # its params moved on (the rail no longer focused)
  ```
  → removed
- L1036:
  ```
  # ended or failed: the same family handed again turns
  ```
  → removed

## Server._slide

- L1085:
  ```
  # a dialog that opened during the reads answered them
  ```
  → removed
- L1086:
  ```
  # A skin drawing no blur asks slide_check=open: the slide opens, unprocessed
  ```
  → rewritten: A skin drawing no blur asks slide_check=open: the slide opens unprocessed.
- L1092:
  ```
  # it wouldn't open: the slide on screen holds
  ```
  → removed

## Server._bind

- L1126:
  ```
  # a bind keeps no tuple url
  ```
  → rewritten: A bind keeps no tuple url.
- L1132:
  ```
  # Tokens before Kodi has the item: bind names this bind, for a fit to see it land;
  # row_fit the measure the skin compares, kept over a re-serve of the same item
  # (the net's), whose text seldom changes; not a late answer's (an again, or
  # one owed to its arrival)
  ```
  → rewritten: Set before Kodi has the item: bind to see it land, row_fit kept over a same-item re-serve.
- L1149:
  ```
  # A new Window each bind: a kept one's ControlList rebinds all it was ever given
  ```
  → rewritten: A new Window each bind: a kept one's ControlList rebinds all it was given.
- L1152:
  ```
  # aside: the bind lands on Kodi's next frame
  ```
  → rewritten: On a thread, as the bind lands on Kodi's next frame.
