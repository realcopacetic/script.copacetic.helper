# Comments removed or rewritten: `resources/lib/windows/controls.py`

Copied verbatim by cleanup batch H5; line numbers are main at 4b712b9. Deleted in F1.


## BaseControlHandler

- L56:
  ```
  # Value controls that accept a declarative onclick ('confirm' gates the
  # intrinsic write; any other type runs after it). Buttons consume their
  # onclick inside _on_interact and must stay False.
  ```
  → rewritten: Value controls set this to run an onclick ('confirm' before their write, any other after); buttons run theirs in _on_interact.

## BaseControlHandler.__init__

- L87:
  ```
  # Storage semantics come from the session mapping, not the control:
  # controls carry no mode of their own.
  ```
  → removed
- L93:
  ```
  # set by DynamicEditor.onInit
  ```
  → rewritten: Set by DynamicEditor.onInit.
- L94:
  ```
  # Last values written to the GUI, keyed by control id: each write
  # waits for the main thread's once-a-frame window, so repeat none.
  # shown, the visibility, is read by the editor to find the rows that change.
  ```
  → rewritten: Each GUI write waits for the once-a-frame slot, so the last values written are kept to skip repeats; the editor reads shown.

## BaseControlHandler._get_setting_value

- L243:
  ```
  # Entries are universally seeded, so a miss means an invalid
  # index — don't mask it with a positional default_order guess.
  ```
  → rewritten: Every entry is seeded, so a miss is a bad index: no default_order guess.

## BaseControlHandler._set_setting_value

- L255:
  ```
  # A linked config implies a field (is_dynamic_linked), so one write serves both
  ```
  → rewritten: A linked config always has a field, so one write serves both.

## BaseControlHandler._raw_labels

- L295:
  ```
  # Pure navigation controls (no field, no role) get no value echo —
  # the identity fallback below exists for item pickers.
  ```
  → removed
- L302:
  ```
  # a multiselect's values
  ```
  → removed
- L312:
  ```
  # A config's items are the skin's and may carry {tokens}; any other value
  # is the user's text, shown as it is: a folder can be named {2020}.
  ```
  → rewritten: Only a config's items resolve {tokens}: a folder named {2020} shows as is.

## BaseControlHandler._interact_with_onclick

- L481:
  ```
  # Kodi flips a radiobutton's drawn selected state natively on the
  # press, before python runs; re-assert every control from stored
  # truth so a cancelled confirm doesn't leave the optimistic flip.
  ```
  → rewritten: Kodi flips a radiobutton before Python runs: redraw if a confirm is cancelled.

## ButtonHandler._build_cfg

- L593:
  ```
  # Fetch items, then resolve display labels from config labels, metadata, or title-case
  ```
  → removed
- L615:
  ```
  # every chosen value, stored joined by the config's separator
  ```
  → removed

## ButtonHandler._on_interact

- L699:
  ```
  # Script actions mutate runtime state in-process during preflight;
  # resync the session instead of entering the value-apply path.
  ```
  → rewritten: Script actions change runtime state in-process: resync, don't apply a value.
- L718:
  ```
  # Same-preset re-pick is a no-op — leave the entry untouched
  ```
  → removed

## EditHandler._on_interact

- L813:
  ```
  # Compare before filtering: leaving an unchanged field must not rewrite it
  ```
  → rewritten: Compare before filtering, so leaving an unchanged field doesn't rewrite it.
- L823:
  ```
  # shown as saved: stripped, filtered for plain text
  ```
  → removed

## EditHandler.update_value

- L841:
  ```
  # An unresolved fallback comes back as its own token: show nothing
  ```
  → rewritten: An unresolved fallback comes back as its own token, so show nothing.
- L844:
  ```
  # The text shown: as last set, or as typed and saved since
  ```
  → removed

## RadioButtonHandler.update_value

- L898:
  ```
  # The first item is "on", as in _on_interact (vertical, not only true);
  # a config filtered to one item can't toggle, so its own value decides.
  ```
  → rewritten: The first item is "on", as in _on_interact; one item shows its own value.

## SliderHandler.__init__

- L928:
  ```
  # True during the refresh the slider's own step runs
  ```
  → removed

## SliderHandler._on_interact

- L941:
  ```
  # Kodi moved the slider before this ran: setting it again in this refresh
  # would undo a step a held key took meanwhile.
  ```
  → rewritten: Kodi has moved the slider already: a second set undoes a held key's step.

## SliderExHandler._on_interact

- L1013:
  ```
  # A mouse click (read as Select) has moved the slider itself: keep it
  ```
  → rewritten: A mouse click (read as Select) has already moved the slider: keep it.
