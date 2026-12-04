# Comments removed or rewritten: `resources/lib/windows/dynamiceditor.py`

Copied verbatim by cleanup batch H5; line numbers are main at 4b712b9. Deleted in F1.


## DynamicEditor.__init__

- L52:
  ```
  # Snapshot here, not in onInit — the post-doModal rebuild comparison
  # must work even if onInit aborts (e.g. contract controls missing
  # from the window XML).
  ```
  → rewritten: Here, not in onInit, so the post-doModal check works if onInit aborts.
- L61:
  ```
  # What each row and the description show, so a refresh writes only changes
  ```
  → removed

## DynamicEditor._source_index

- L129:
  ```
  # No valid selection: never fall back to container_position — under
  # parent_filter a display index is not a source index, so a write
  # through it would land on an arbitrary unfiltered entry.
  ```
  → rewritten: Under parent_filter a display index isn't a source index: no fallback.

## DynamicEditor.onInit

- L140:
  ```
  # Its own id, read while it is the top dialog: a picker it opens later is not
  ```
  → rewritten: Read while this is the top dialog: a picker it opens later would be instead.
- L145:
  ```
  # Colour contract: hidden labels name the palette roles. getControl() wraps
  # a skin label without its text, so read it as the topmost dialog's label.
  ```
  → rewritten: Hidden labels 420 and 421 hold the palette; getControl() can't read them.
- L153:
  ```
  # Build listitems and refresh list
  ```
  → removed
- L169:
  ```
  # Management buttons — reset/close are optional in every window;
  # mutation buttons (add/delete/move) are required in a governed one.
  # Every editor mapping is runtime-backed, so governor presence is
  # the sole gate: governed windows manage their entry list, seeded
  # windows edit fields on a fixed one.
  ```
  → rewritten: Only a governed window (one with a picker or add action) manages its entry list and needs the add, delete and move buttons.
- L180:
  ```
  # Attach handlers to dynamic controls
  ```
  → removed
- L196:
  ```
  # Build focus-ID → handler index for direct dispatch
  ```
  → removed
- L202:
  ```
  # Empty list (e.g. filtered view with no children): a governed one adds.
  ```
  → removed
- L205:
  ```
  # Still empty after a cancelled add, or no state row yet with no tab strip
  # to focus: no key could reach the window to close it.
  ```
  → rewritten: Still empty with nothing to focus: no key could reach the window to close it.
- L212:
  ```
  # Focus lands on the skin-declared host_focus, else on the list.
  ```
  → removed
- L215:
  ```
  # onAction runs after Kodi has handled the key, so it acts on the
  # focus the last action left: the first press must find it here.
  ```
  → rewritten: onAction runs after Kodi moves focus, so seed the focus it leaves.
- L220:
  ```
  # Delete stays off on a one-entry list from the start, not only once moved
  ```
  → removed

## DynamicEditor._attach_mgmt_buttons

- L238:
  ```
  # Kodi logs a missing control as an EXCEPTION before raising
  # (PythonSwig.cpp.template), so look up only those the skin names
  ```
  → rewritten: Kodi logs a missing control as an EXCEPTION before raising (PythonSwig.cpp.template), so look up only the ones the skin names.

## DynamicEditor._scan_controls

- L258:
  ```
  # Rebrand borrowed controls to the session mapping; preserve
  # the original on source_mapping for native-vs-borrowed checks.
  ```
  → removed

## DynamicEditor._build_dicts

- L274:
  ```
  # A stored label, icon or description reaches the row only through the
  # template's {token}, never as a template of its own: blank before **tpl.
  ```
  → rewritten: Blank stored values before **tpl: they reach the row only through {tokens}.

## DynamicEditor._apply_row_visuals

- L306:
  ```
  # A row with no icon template keeps the art it has
  ```
  → removed
- L308:
  ```
  # Expose resolved entry (metadata + stored + config defaults) as properties
  ```
  → removed

## DynamicEditor._ring

- L366:
  ```
  # its token, a Home property
  ```
  → removed

## DynamicEditor._refresh_ui

- L383:
  ```
  # A page with nothing to focus: the rail's Right stays put (editor.xml)
  ```
  → rewritten: With nothing to focus on the page, editor.xml keeps the rail's Right in place.

## DynamicEditor._draw_handlers

- L410:
  ```
  # Labels and visibility each wait for Python's once-a-frame slot
  # (Application.cpp:1849-1862): the time shows whether the burst straddled a
  # frame. The labels go inside, or a row about to hide shows the new one's
  ```
  → rewritten: Each write waits for Python's once-a-frame slot (Application.cpp:1849-1862), so the time shows whether the burst straddled a frame.
- L415:
  ```
  # a failed label mustn't leave the skin's column hidden
  ```
  → rewritten: Labels change inside page_turning, or a hiding row shows the next one's.

## DynamicEditor._update_mgmt_buttons

- L482:
  ```
  # As BaseControlHandler.set_enabled: an unchanged state isn't written
  ```
  → removed

## DynamicEditor._on_action

- L519:
  ```
  # A mouse click acts as Select: the window has no onClick.
  ```
  → rewritten: A mouse click acts as Select, since the window has no onClick.
- L528:
  ```
  # Exit targets are only recorded by actions on host_focus; seeing
  # one ⇒ close, the exit router performs the window change.
  ```
  → rewritten: Only host_focus records an exit target: close and let the exit router move.
- L537:
  ```
  # Move Up/Down on management buttons
  ```
  → removed
- L552:
  ```
  # List or handler interactions
  ```
  → removed
- L558:
  ```
  # Kodi redraws a pressed control itself, whether focus was already there
  # or came with the press (a mouse click)
  ```
  → rewritten: Kodi redraws a pressed control itself, even one a mouse click focused.
- L570:
  ```
  # Handler interactions — only with valid selection
  ```
  → removed
- L584:
  ```
  # Back leaves the row for the list, refreshed for the list below
  ```
  → removed
- L588:
  ```
  # Description — always update (mgmt buttons have descriptions too)
  ```
  → removed
- L591:
  ```
  # Management buttons looked up at open — Add works on empty lists;
  # up/down/delete need a selection
  ```
  → rewritten: Add works on an empty list; up, down and delete need a selection.
- L606:
  ```
  # Back on host_focus exits the host's system, not into the editor.
  ```
  → removed
- L612:
  ```
  # SetFocus is queued, so getFocusId() still gives the row: name the list
  ```
  → rewritten: SetFocus is queued; getFocusId() still gives the row: name the list.
- L615:
  ```
  # don't fall through to super
  ```
  → removed
- L616:
  ```
  # hosted: the list steps back to the tab strip first
  ```
  → removed

## DynamicEditor._on_list_scroll

- L642:
  ```
  # Rows hide and show one at a time: no flag meanwhile, or a Right finding no
  # row sends FirstPage to the rail.
  ```
  → rewritten: Rows change one at a time: unflagged, a Right finding no row turns the page.
- L647:
  ```
  # rings once for the move
  ```
  → removed

## DynamicEditor._on_add

- L713:
  ```
  # Find the governing handler. Prefer one native to the session
  # mapping; fall back to a borrowed one if none is native.
  ```
  → removed
- L725:
  ```
  # Control definitions promised a governor but its XML control
  # failed to attach — abort rather than silently inserting a
  # preset the mapping may not define.
  ```
  → rewritten: Abort rather than insert a preset the mapping may not define.
- L731:
  ```
  # Dialog before insert — determines preset and/or field data
  ```
  → removed
- L746:
  ```
  # Optional chained action declared per-item on the picker.
  # If the chosen item maps to a handler name, run that handler's
  # onclick action (e.g. browse, input, select, colorpicker)
  # before inserting. User cancel of the chained action = no
  # insert.
  ```
  → rewritten: A picker item may chain a handler's onclick; a cancel inserts nothing.
- L767:
  ```
  # Insert entry
  ```
  → removed
- L781:
  ```
  # Select the new entry first — handlers resolve their target entry
  # through the editor's selection state, so this must precede apply.
  ```
  → rewritten: Select it before applying: handlers find their entry by the selection.
- L786:
  ```
  # Apply browse data (add_action only — picker seeds via metadata)
  ```
  → removed
- L790:
  ```
  # Apply picker chained action result (if any)
  ```
  → removed
- L795:
  ```
  # Re-sync listitem visuals with any fields the applies just wrote
  ```
  → removed
- L804:
  ```
  # mapping_changed=True refreshes handlers (a new entry's metadata resolves at
  # read time, resolved_entry: no _seed_metadata needed)
  ```
  → removed

## DynamicEditor._on_delete

- L820:
  ```
  # Clean up children that referenced the deleted entry
  ```
  → removed

## DynamicEditor._on_reset

- L899:
  ```
  # Delete descending — each removal shifts later indices left, so
  # ascending deletion with pre-captured indices removes the wrong
  # entries once two or more children exist.
  ```
  → rewritten: Delete from the end, as each removal shifts later indices left.

## DynamicEditor._finalize_selection

- L948:
  ```
  # Picker path calls _refresh_handlers_after_mapping_change
  # directly, so that method must validate+render as a unit; the
  # extra pass here for _on_add/_on_reset is redundant but cheap.
  ```
  → rewritten: The picker calls this too, so it renders as a unit; the repeat is cheap.
