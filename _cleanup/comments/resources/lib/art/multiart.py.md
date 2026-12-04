# Comments removed or rewritten: `resources/lib/art/multiart.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L27:
  ```
  # TMDb sizes for multiart extras: original backdrops run to 3840x2160 and every
  # new slide downloads on first show (overlay texture, blur, icon blur).
  ```
  → rewritten: Capped, as TMDb originals run to 3840x2160 and each new slide downloads on first show.

## build_multiart_dict

- L67:
  ```
  # TMDb keys are bare
  ```
  → removed
- L82:
  ```
  # one image never seeds: first doesn't make two
  ```
  → rewritten: One image never seeds: first doesn't make two.

## slide_opens

- L224:
  ```
  # a share's or the web's
  ```
  → removed

## seed_registers

- L263:
  ```
  # keep: the window holds the controls' native refs
  ```
  → rewritten: Kept, as the window holds the controls' native references.
- L268:
  ```
  # A live register never reads empty, so the empty read-back proves the resets
  # are dispatched; each main image then reads back only after its own dispatch,
  # so the extras land a pass later, after a frame at index 0 (notes: handshake).
  ```
  → rewritten: A live register never reads empty, so an empty read-back proves the resets went out; each main image reads back after its own, so extras land a pass later.

## seed_multiart

- L403:
  ```
  # Python's label reads answer for the topmost window; a dialog keeps its own keys,
  # as the window under it seeds the same register id
  ```
  → rewritten: Label reads answer for the topmost window, and a dialog seeds the same register id as the window under it, so each keeps its own keys.
- L412:
  ```
  # Interruptor guard: a refire that would reseed the identical set for the
  # SAME item and visit into a live register (announcement invalidation,
  # viewmenu return) is a pure no-op — the rotation continues untouched. A new
  # item or a new visit (back from the rail) always reseeds, so every arrival
  # restarts on the main image. A cleared register has an empty label and
  # never skips; a scope change never skips.
  ```
  → rewritten: Reseeding the same set for the same item and visit into a live register is a no-op; a new item or visit, a cleared register or a scope change always reseeds.
- L443:
  ```
  # A window serve that outlived its window leaves the live window's keys alone
  ```
  → rewritten: A window serve that outlived its window leaves the live window's keys alone.
