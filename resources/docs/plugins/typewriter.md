# Typewriter Helper

Types a label into a textbox one character at a time. The textbox grows one line at a
time as the text wraps, up to a line limit. The run stops at once if focus moves on.

## Plugin path

```xml
<control type="list" id="9600"><!-- hidden helper container; id is an example -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=typewriter&amp;target=50&amp;focus_guard=$INFO[Container(50).CurrentItem]&amp;label=$INFO[Container(50).ListItem.Label]&amp;target_id=4020&amp;anchor_id=4030&amp;valign=bottom&amp;track_h=37&amp;max_lines=3</content>
</control>

<control type="textbox" id="4020">
  <width>800</width>
  <height>37</height>
  <font>font30</font>
</control>
```

The path returns no list items. It drives the textbox directly.

**Served.** The service can type the line as one of its [served lists](../service/serve.md).
Give it a list of its own, named in the ring after the lists its label and colour read,
and a probe holding these params without the `plugin://…?` prefix. In Copacetic
those are list `9020` and probe `6920`. The line types on a thread of its own, so the
rest of the ring isn't held up. The list gets one blank item, whose
[properties](../service/serve.md#the-bind) say which move the line was typed for. The
line stops at the next move, as a plugin run's does, and a repeated ring leaves a line
that still stands.

## Controls the skin provides

- A **textbox** with id `target_id`, in the current window (with `dialog=true` or
  `target=item`, in the info dialog). It must be a textbox: the helper reads
  `Container(<target_id>).NumPages` to know when the text has wrapped. The helper sets
  its position, width, height and text, and makes it visible when typing starts.

## Parameters

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `target_id` | control id | — | **Required.** The textbox. |
| `label` | any text | — | **Required** unless `reset=true` or `file` is passed. The text to type. |
| `file` | a file's path | — | Used only when `label` is empty: the file's name is typed, its extension dropped and underscores read as spaces (`.../Screenshot_01.jpg` types `Screenshot 01`). The name is taken as Kodi takes it: options after a `?` (on a web path also `;`, `#` or `|`) are cut first. For items Kodi lists with no label, such as an add-on's screenshots. |
| `reset` | `true`, `false` | `false` | Stop any run on this textbox and hide it. See [Resetting](#resetting). |
| `max_lines` | whole number | `3` | Most lines the textbox may grow to. |
| `start_delay` | seconds (decimal) | `0` | Wait before typing starts. Focus is checked again after the wait. |
| `whole` | `true`, `false` | `false` | Show the label in one step instead of a character at a time. The box still grows as step 6 describes. |
| `max_time` | seconds (decimal) | `0` | Longest a one-line label may take to type. A second line adds half as much, a third a third as much, and so on up to `max_lines`. A label that would take longer at one character a step has its characters spread evenly over the steps that fit, so it types at an even pace and ends on time. `0` types one a step. |
| `fit_font` | a Font.xml font name | — | The font the textbox draws in. The label is cut to `max_lines` at the box's width with an ellipsis, and the box narrows to its widest line, so `halign` places the text itself. A label with Kodi tags, or no words, is left whole in the whole box. |
| `visit` | any text | — | If passed, even empty, the run only goes ahead when it equals `Window(home).Property(artwork_visit)`. |
| `target` | container id, or `item` | — | Container the label belongs to. Used by the focus guard and the window properties below. `item` means the window's own item (an info dialog's); `typewriter_container` is then empty. |
| `dialog` | `true`, `false` | `false` | The controls are in an info dialog, not the current window. `target=item` implies it. See [Plugin Helpers](plugin_helpers.md#the-focus-guard). |
| `focus_guard`, `focus_ids`, `identity_labels`, `identity_container` | | | Focus guard. See [Plugin Helpers](plugin_helpers.md#3-guarding-against-fast-scrolls-and-container-moves). |

Placement parameters (`coords`, `anchor_id`, `inset`, `track_w`, `track_h`, `halign`,
`valign`, `hpad`, `vpad`, `outside`) set where the textbox goes. See
[Placement Options](placement.md). Two of them work differently here:

- **`track_h` is the line height.** It must match the font's line pitch, or the
  text is clipped. Without it, the line height is 30 and the box used for alignment
  is `30 × max_lines` tall.
- **`valign` also sets the growth direction.** `top` grows downwards, `bottom` grows
  upwards, `center` grows both ways.

The textbox width is the rectangle's width, or with `fit_font` the label's widest line.

## What happens on each run

1. With `visit` passed (even empty): if it does not equal
   `Window(home).Property(artwork_visit)`, the run stops. This drops replays of old
   cached paths (for example after `ReloadSkin()`) and a path read while the property
   was cleared, as the live path fires again anyway.
2. The focus guard is checked.
3. `Window(home).Property(typewriter_container)` is set to the container id
   (`identity_container`, else `target`; empty when neither is passed), and
   `Window(home).Property(typewriter_pos)` to the item identity the guard checks: the
   run's `focus_guard`, else the `identity_labels` values read as the run starts;
   empty when neither is passed.
4. The run claims `Window(home).Property(typewriter_current_<target_id>)` with a unique
   value.
5. After `start_delay`, the textbox is cleared and placed one line tall. It is made
   visible once `Control.GetLabel(<target_id>)` reads empty, checked every 25 ms, so
   the old text doesn't show: the clear is a thread message Kodi delivers at its next
   main-loop pass, which can come later than any fixed wait. After eight checks it is
   made visible anyway, as an older run's last text can land after the clear. Under a
   modal dialog the read is empty at once (Kodi reads the topmost modal first), so
   there the old line can still show for a frame.
   A label with more to type than `max_time` goes into the box whole here, in a clear
   colour instead of empty, so Kodi can count its lines. Under a modal dialog, or
   with Kodi tags in it, it counts as one line.
6. One character is added every 25 ms (with `max_time`, a label too long to finish in time has its characters spread evenly over the steps that fit: one or two a step for a 40-character, one-line label at `max_time=0.7`; with `whole=true`, the whole label at once). The rest of the word being typed is sent with
   it in a clear colour (`[COLOR 00ffffff]`), so Kodi wraps a word that won't fit
   before its first letter shows, not part-way through. After each character, once the
   textbox shows the new text, the helper reads `Container(<target_id>).NumPages`. When
   it is above 1, the textbox grows to fit the text, up to `max_lines`, in the
   direction `valign` sets.
   After the last character the helper checks for up to four more steps, so a wrap
   on the last character is not missed. A modal dialog over the run's window (a
   context menu, the busy dialog) hides the textbox from those reads, so the checks
   wait, every 0.25 s, for it to close, then grow the textbox in one step.

After every 25 ms wait the run checks the focus guard and the claimed property, so
the textbox never shows or grows for a run that is no longer current. When either
fails the run stops and clears the textbox, unless another value is now in
`typewriter_current_<target_id>` and its own window is still in front: then it
leaves the textbox to the newer run or reset, even if focus also moved on. Another
window's or dialog's run or reset can't reach this window's textbox, so a run behind
one always clears. During the last four checks the run stops and keeps its finished
line.

## Resetting

A newer run always takes over from an older one on the same textbox. To stop a run
without starting another, either:

- write any other value into the property from the skin, for example
  `SetProperty(typewriter_current_4020,scroll,home)` in an `<onfocus>`; or
- call the path with `reset=true`:

```xml
<content>plugin://script.copacetic.helper/?info=typewriter&amp;reset=true&amp;target_id=4020</content>
```

`reset=true` writes `scroll` into `typewriter_current_<target_id>`, hides the textbox
and clears `typewriter_container` and `typewriter_pos`.

Use the skin side for anything that must vanish at once. A plugin run can take a
moment to start.

## Window properties

| Property (home window) | Set by | Value |
|---|---|---|
| `typewriter_container` | each run; cleared by `reset=true` | Container id the label belongs to. |
| `typewriter_pos` | each run; cleared by `reset=true` | The item's identity in that container, as the guard checks it: `focus_guard`, else the `identity_labels` values; empty with neither. |
| `typewriter_current_<target_id>` | each run, `reset=true`, or the skin | The value of the run allowed to type. |

Compare `typewriter_container` and `typewriter_pos` with the live container to tell
whether the text on screen still belongs to the focused item.

## Skin contract

- `Window(home).Property(artwork_visit)` must be set by the skin when you pass
  `visit`. Set it once per focus change, then pass the same value in `visit`.
