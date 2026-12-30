# Runtime State & Dynamic Editor

Two halves: the **settings file** (`runtime_state_<skin id>.json`) where every user choice lives, and the **editor windows** that write it. The file first — it exists and matters even if you never open a window.

---

## The settings file

One list of entries per dynamic mapping:

```json
{
  "widgets": [
    {
      "runtime_id": "e1b39d85-a10b-5672-a48e-296db8bc1e38",
      "mapping_item": "latest_movies",
      "parent": "3ad35bab-f50e-5752-be73-c515e4f6b555",
      "layout": "strip"
    }
  ]
}
```

- `runtime_id` — the entry's permanent id.
- `mapping_item` — which mapping item this is an instance of.
- `parent` — the owning entry's id, for mappings with a [`parent_mapping`](07-includes.md#parent-and-child-lists).
- Everything else — settings the user has actually changed (or that an add dialog filled in).

### Life of the file

**One per skin.** The file lives in the helper's profile folder (`special://profile/addon_data/script.copacetic.helper/`), named after the active skin's add-on id, e.g. `runtime_state_skin.copacetic2.json`, beside that skin's resolver cache (`resolver_cache_skin.copacetic2.json`). Each skin that opts in keeps its own pair, so two skins with the same mapping names never show or rewrite each other's choices, and switching back to a skin whose outputs are current needs no rebuild. Each Kodi profile has its own folder, so its own files too.

**Created** on first run: every dynamic mapping gets entries from its `default_order` (or full `items`). A dynamic mapping added to your skin later gets its entries the same way on the next start. A [fixed list](#fixed-vs-editable) with no `default_order` also gains rows for items added to its `items` later, so a new content type shows up without a reset, and loses the rows of items removed from it that hold no saved choice, so a dropped category doesn't linger as a blank row (a row with saved choices is kept, last, until its item returns; meanwhile it isn't built and doesn't show in the settings window). A saved value of a field that moves to another item's `config_fields` follows it to that item's row (unless that row has its own), when exactly one listed item seeds the field. Its rows are kept in `items` order on every start, so a returning or reordered item takes its own slot. Editable lists do none of this, because a missing row there may be one the user deleted. In any list, a row whose item has left `items` (after a skin update, say) stays in the file but isn't built and doesn't show in the settings window, and `{index}` numbers the rows after it without a gap; so does a row whose item's [`filter`](02-mappings.md#metadata--what-each-item-knows) is false. Rows the settings window's Add made from a browsed path carry their own fields, so they are always built. If the file can't be read (broken JSON, or anything but an object), the next write moves it aside with `.bak` added to its name (or `.bak1`, `.bak2` … if that name is taken) and logs an error, then starts from the defaults, so the old choices can be repaired by hand. If it can't be moved, it stays, and the new state is held in memory instead of written.

Each entry stores only its identity — `runtime_id`, `mapping_item` and, if the item's metadata has one, `parent`. Metadata is read from the mapping live, not copied.

**Settings appear when changed.** An untouched setting isn't stored; it reads its config default live, every time. Two consequences worth knowing: changing a default in your templates instantly reaches every entry the user never overrode, and an entry in the file tells you exactly what the user has deliberately set — nothing more. A stored value that the setting's config doesn't offer for that entry (after a hand edit, a downgrade, or a rule that now removes it) is read as if unset: the item's metadata value if it has one, else the config default. The file itself is left as it is; the settings window corrects it when it opens.

**Ids are stable where it counts.** Automatic entries (first creation, and every reset) get the *same* id every time — derived from the mapping and item name, not random. An item that `default_order` lists again also counts its repeat (the first listing keeps the plain id), so two rows of one preset get two ids. Reset the list and the ids come back identical, so baked XML references and parent links keep working. Entries the *user* adds get random ids, because there's nothing stable to derive them from.

### Parent links

A child item's metadata names its parent by item name (`"parent": "movies"`). When entries are created, that name is swapped for the parent entry's id. From then on the link is by id, so reordering either list changes nothing.

Two maintenance behaviours keep links sane:

- **Reset remaps.** Resetting the *parent* mapping recreates its entries with the same ids — and any children pointing at a surviving parent are re-linked to the fresh entry. Children whose parent didn't survive move to their own item's metadata `parent` among the new defaults; they are removed only when that isn't one of them.
- **Deletes prune orphans.** Deleting an entry also removes any children in other mappings that pointed at it, and their own children in turn, so no widget lingers attached to a menu item that's gone, and no tab lingers on one of its widgets.
- **New parents get their children.** With `"seed_with_parent": true` on the child mapping, a parent entry the editor adds, or switches to another item, gets the child items whose metadata `parent` names its item, when it has no children yet. See [Includes → Parent and child lists](07-includes.md#parent-and-child-lists).

### Reset vs rebuild

They're different operations and the difference matters:

| | Keeps user choices? | Regenerates output XML? |
|---|---|---|
| **Rebuild** (`action=rebuild`, editor close, dev-mode start) | Yes | Yes |
| **Reset** (`reset=true`, dev-mode "Reset and rebuild") | No — the active skin's whole file goes back to defaults, after a yes/no dialog | Yes |
| **Undo last reset** (`undo=true`) | Brings back the file the last reset set aside | Yes |
| The editor's **Reset** button | No — for that mapping only (or one parent's entries; under `controls` or `item`, only the fields its controls edit in the rows it lists) | Yes, when the window closes |

Removed or reordered `items`, changed `default_order` or an item's `parent`, and want the *list itself* regenerated? That's a reset for an editable list. A fixed list follows `items` on its own: new rows, order, saved values following a field to its new item, and dropping removed items' rows that hold no saved choices. Other metadata and `config_fields` changes are read live, so a rebuild is enough.

---

## Opening a settings window

```
RunScript(script.copacetic.helper,action=dynamic_settings_window,name=widgetsettings,mapping=widgets)
```

| Parameter | Accepted values | Default | What it does |
|---|---|---|---|
| `mapping` | A dynamic mapping name | — (required) | Which mapping this window edits. Without it nothing opens and an error is logged. |
| `name` | Window XML file name, without `.xml` | `dynamic_window` | Which window file to open |
| `parent` | An entry's `runtime_id` | — | Show only that parent's entries — see below |
| `pick_parent` | `true` | off | Ask which parent first — see below |
| `heading` | Text or `$LOCALIZE[id]` | — | The heading of `pick_parent`'s list |
| `controls` | Comma-separated mapping names | `mapping` | Load these mappings' controls in place of `mapping`'s own — see below |
| `controls_from` | Comma-separated mapping names | — | Also load these mappings' controls — see below |
| `item` | A mapping item name | — | List only that item's entries — see below |
| `host` | A window name | — | Bind the session to a real window — see [Hosting](#hosting--binding-an-editor-to-a-real-window) |
| `open_delay` | Milliseconds, a whole number | `0` | Wait this long before opening, for example until a slide on the host window has ended: Kodi draws nothing while it reads the window's XML. With `host`, a `host_exit_target` set meanwhile is followed as the window opens (see [the exit verdict](#hosting--binding-an-editor-to-a-real-window)) |
| `host_focus` | A control id | — | Where focus lands when the window opens, with or without `host`; Back on it closes the window. It must be visible and able to take focus when the window opens, as the first action is handled as pressed on it. Without it, focus goes to the list. |
| `first_focus` | A control id, or empty | `host_focus` | Where focus lands when the window opens, in place of `host_focus`, which still takes Back. Empty (an empty `$INFO`) means `host_focus`. The same rules apply: visible and able to take focus at once. |
| `optional_buttons` | `reset`, `close` (comma-separated) or `none` | `reset,close` | The optional buttons your window has, Reset (414) and Close (415); only these are looked up — see [What your window XML must contain](#what-your-window-xml-must-contain) |
| `focus_item` | A mapping item name | first row | Highlight the first entry of that item when the window opens |
| `ring` | A [served ring](../service/serve.md#the-ring), `serve?…` with no `is` | — | Sent when the window opens and at each row change, or a change to the selected row, in the editor's own window, so its served lists follow the row (for example `serve?lists=9370:6937&mark=moved_preview&wait=225`) |

**`parent=<runtime_id>`** — limit the session to one parent: only that parent's entries appear, adds arrive with `parent` already set and slot in next to their siblings, and moves, deletes, and Reset stay inside that parent. The full walkthrough — why, the template handshake, and the resolved output — is in [Includes → Parent and child lists](07-includes.md#parent-and-child-lists).

**`pick_parent=true` + `heading=<text>`** — for a button that belongs to no parent: lists the entries of the mapping's `parent_mapping` by their `label`, then opens the session on the one picked, as `parent` does. A control's action can fill it from a field, so one button serves both set-ups. Copacetic's Widgets button asks for the menu item only when each has its own widgets:

```
RunScript(script.copacetic.helper,action=dynamic_settings_window,name=widgetsettings,mapping=widgets,pick_parent={widgets_per_menu},heading=$LOCALIZE[31349])
```

**`controls_from=<mapping>`** — also load another mapping's controls into this window. For when two mappings share a shape and one window serves both — the shutdown menu borrows the main menu's controls:

```
RunScript(script.copacetic.helper,action=dynamic_settings_window,name=menusettings,mapping=shutdownmenu,controls_from=mainmenu)
```

Every control in the session edits the *session's* mapping, whoever it was borrowed from. Only borrow when the fields really match — a borrowed control naming a field the mapping doesn't have will create it on first write.

**`controls=<mapping>` + `item=<mapping item>`** — a smaller window over part of one entry. The controls file names a mapping of its own, which needs no mapping definition, and its controls edit the session's mapping as borrowed ones do. Its Reset clears only the fields its controls edit, in the rows it lists. Copacetic's Effects page edits the Home entry of its `copacetic` mapping with the controls of `effects` alone:

```
RunScript(script.copacetic.helper,action=dynamic_settings_window,name=effectssettings,mapping=copacetic,controls=effects,item=home)
```

**`host=<window>` + `host_focus=<control id>`** — bind the session to a real window instead of floating it over whatever was open. The window becomes a shell whose only job is to open the editor — see [Hosting](#hosting--binding-an-editor-to-a-real-window).

---

## One place's own settings

A mapping's rows are per item: every films list shares the `movies` row. To let one place (a playlist, a folder, one show's seasons) differ, open the editor with `override=<infolabel>` and `item=<mapping item>`. The addon adds a second row for that item, copied from the item's own settings, and lists only that row. It carries these extra fields, which your templates read as tokens:

| Field | Example | What it is |
|---|---|---|
| `override` | `override_1a2b3c4d` | The row's name, and the skin string that holds the place |
| `override_info` | `Container.FolderPath` | The infolabel that tells the place |
| `override_value` | `special://profile/playlists/video/Kids.xsp` | What it reads there. Don't write it into a condition: a path can hold characters Kodi's parser reads as operators |
| `override_alias` | `override_1a2b3c4d_alias` | On a playlist in Kodi's own playlist folders only: the skin string with the folder's other spelling (`special://videoplaylists/…`), as Kodi keeps whichever one the playlist was opened by. Playlists of the `mixed` folder, or of a playlist folder moved in Kodi's settings, have no second spelling here |
| `label` | `Kids films • $LOCALIZE[20342]` | The place's name and the item's label |

**Your templates decide what the row does.** Both rows are looped over like any others, so without a rule of their own they would both apply. Use the optional token `{override?}`, empty on ordinary rows, to tell them apart, and compare the place with the skin string:

```json
"content_landing_{window}_{index}": {
  "rules": [
    { "condition": "contains([{override?}], override_)", "type": "assign", "value": "{match} + Skin.String({override?}) + String.IsEqual({override_info?},Skin.String({override?}))" },
    { "type": "assign", "value": "{match} + !$EXP[override_landing_{window}_{content_type}]" }
  ]
}
```

- The item's first row stays the ordinary one, so `{@mapping:item.field}` and `skin_mirrors` never read a place's.
- Reset in the ordinary editor leaves these rows alone. They go one at a time, or all at once, with Remove, which replaces Reset in an `override` window, and with a `rebuild` with `reset=true`.
- The skin strings are checked against the settings file at every start and every write. A removed row's are cleared after the rebuild. A `reset=true` leaves them, unread.
- `Skin.String({override?})` alone is true while the string holds something. Without it, a lost string would match every page whose infolabel is empty.
- Kodi compares strings without case, so two paths that differ only in case share a row. So do two shows of one title, when the infolabel is `Container.ShowTitle`.
- Kodi picks a list's item layouts as the listing arrives, before a hidden control testing the place has been processed. Give those the comparison itself, not `Control.IsVisible`.

---

## Hosting — binding an editor to a real window

The editor is a modal dialog, and sometimes that's the wrong shape: a dialog can't be a destination in the window stack, can't be tab-switched to with `ReplaceWindow`, and closing it lands wherever it was floating. Hosting makes an editor stand in for a real window — the skin-settings surface is the built-in example: `skinsettings` is a shell, and the `copaceticsettings` editor *is* the window as far as the user can tell.

**The invariant:** host visible ⇒ editor open. The shell is never a destination in its own right.

Two Kodi engine facts shape the design, and explain why the exits run through python instead of skin actions:

- `ReplaceWindow` is refused while any modal lives — a skin action list can't close-and-replace a python modal.
- `doModal()` returns ~200 ms before the GUI finishes tearing the dialog down, and until then builtins and infolabels address the dying dialog. The helper waits (up to a second) for the dialog to leave the top before touching windows or the editor properties below, and the exit router then waits (up to a second more) until no modal dialog is left, as a busy dialog over the host would refuse its `ReplaceWindow`.

### The contract

| Hook | Who writes it | Typical value | Meaning |
|---|---|---|---|
| `host` (kwarg) | skin, at invocation | `skinsettings` | Names the shell, so the router can tell back-exit from external teardown |
| `host_focus` (kwarg) | skin, at invocation | `4610` | Control id where focus lands on open |
| `active_editor_name` (`Window(home)` property) | python | empty ↔ window name | Session gate — see below |
| `host_exit_target` (`Window(home)` property) | skin, at moment of intent | empty ↔ a window name | Exit verdict — see below |

**The session gate.** The shell's forwarding onload must be conditioned on the gate, or reloads under a closing dialog re-enter the session:

```xml
<onload condition="String.IsEmpty(Window(home).Property(active_editor_name))">RunScript(script.copacetic.helper,action=dynamic_settings_window,name=copaceticsettings,mapping=copacetic,host=skinsettings,host_focus=4610)</onload>
```

The gate stays closed until the session has finished, close-time rebuild included, and
reopens only after the other properties are restored. `ReloadSkin` is sent after that,
and its re-init of the shell starts the next session. A shell entered during the
rebuild therefore waits for the reload instead of starting a session that the closing
one would then clear. That is why the shell still gets a reload when the rebuild wrote
no file (see [On close](#on-close)), if it is the active window once the session has
closed.

**The exit verdict.** Any control in the session may record a forwarding address — write a window name to `host_exit_target` and the editor closes itself; once the dialog has left the top and no modal dialog is left (see above), the router runs `ReplaceWindow(<target>)`. Close with the verdict *empty* (Back on `host_focus`) and the router leaves the whole system with `Action(Back)`. Two verdicts, nothing else: forward, or leave.

```xml
<onright>SetProperty(host_exit_target,$INFO[Container(3000).ListItem(1).Property(window)],home)</onright>
```

The verdict is only read from actions issued while `host_focus` is focused — put the recording control there.

### What the shell needs

A background, an inert focus anchor, and the gated onload. Nothing else — the editor dialog carries the whole UI:

```xml
<control type="button" id="3"><!-- inert focus anchor -->
  <visible allowhiddenfocus="true">false</visible>
</control>
```

### Polish

Gate the editor window's close fade on the verdict so a forward is instant while a back-exit keeps its fade:

```xml
<param name="fadeout" value="String.IsEmpty(Window(home).Property(host_exit_target))" />
```

### Composition

Hosting composes with the other session kwargs. Editors opened *from inside* a hosted session (`parent=`, or plain drill-in buttons) behave as nested sessions: they skip the exit router, and the rebuild waits for the outermost — hosted — session to close, so a whole visit rebuilds once (and reloads if a file changed).

---

## Fixed vs editable

**Fixed list** (view settings): no control has a `role`. One row per automatic entry; the user edits each row's settings but the list itself never changes. The addon enforces this — without a role, the mutation buttons (410–413) are never attached. The addon doesn't hide them, so leave them out of a fixed list's window XML, or hide them yourself.

**Editable list** (widgets, menus): one control has `role: "item_picker"` or `"add_action"` — see [Controls → The Add control](06-controls.md#the-add-control-item_picker-and-add_action). The management buttons appear and the user adds, deletes, and reorders. If the list opens empty (for example a parent with no children yet), the editor runs Add straight away; cancel it and the window closes. An empty fixed list (its mapping has no entries yet, or the settings file couldn't be read) closes at once, as nothing in it could take focus, unless `host_focus` gives focus somewhere to land.

The right-hand controls work the same in both: each edits one setting on the highlighted row. Writes happen immediately as the user changes things — Close doesn't "save", it just ends the session.

---

## What your window XML must contain

| Control | ID | Purpose |
|---|---|---|
| List | 100 | The left-hand list. Filled automatically. |
| Textbox | 6 | Description text at the bottom. Set automatically. Must be a `textbox`: the addon sets it with `setText`. |
| Your controls | as declared | IDs matching each control template's `id`. A sliderex also needs its button at the id + a trailing `0`. |
| Colour labels | 420 / 421 | Optional. Hidden labels whose *text* names your focused / unfocused colours; used to tint sliderex value text. White / 50% white if absent. |
| Mutation buttons | 410–413 | Required in an editable list: all four. Without an Add control they are never attached, and not hidden either. |
| Reset / Close | 414–415 | Optional in every editor window. Reset returns settings to defaults; Close ends the session (Back from the list does too; in a hosted window it goes to `host_focus` first, and Back there closes). Kodi logs a 'Non-Existent Control' line for each one the editor looks up and can't find: a window without both passes [`optional_buttons`](../script/actions.md#dynamic_settings_window) naming those it has (`none` for neither). |

| Button | ID | Does |
|---|---|---|
| Add | 410 | Run the Add control's dialog, then insert. Cancel = nothing written. |
| Move up | 411 | Swap with the row above |
| Move down | 412 | Swap with the row below |
| Delete | 413 | Remove the row (disabled when only one is left) |
| Reset | 414 | Back to defaults — the whole mapping, or only the open parent's entries — with a confirm dialog |
| Close | 415 | Save and close |

You only supply focusable buttons; the editor handles the presses. A mouse click counts as Select, on the list, the controls and these buttons. Only Add, Move up/down, and Delete require the Add control — Reset and Close work in fixed lists too.

The editor looks these buttons up when the window opens. If a required one is missing, it stops while setting up and the window stays empty, as with the list and the textbox. A missing Reset or Close is skipped.

### A minimal window XML

Add your own styling. The list (100) and the description textbox (6) are required, and so are 410–413 when a control has a `role` — without them the editor stops while setting up and the window stays empty. Reset (414) and Close (415) are optional:

```xml
<?xml version="1.0" encoding="utf-8"?>
<window type="dialog" id="1105">
  <controls>
    <control type="list" id="100">
      <!-- your geometry, itemlayout and focusedlayout; label from ListItem.Label,
           icon from ListItem.Icon -->
      <onright>200</onright>
    </control>

    <control type="grouplist" id="101">
      <onleft>100</onleft>
      <!-- one control per template, ids matching: -->
      <control type="button" id="200" />          <!-- e.g. the Add control -->
      <control type="slider" id="202" />          <!-- sliderex: slider... -->
      <control type="button" id="2020" />         <!-- ...plus its label button -->
      <control type="radiobutton" id="203" />
      <control type="edit" id="206" />
    </control>

    <control type="grouplist" id="102">
      <control type="button" id="410" />  <!-- Add -->
      <control type="button" id="411" />  <!-- Up -->
      <control type="button" id="412" />  <!-- Down -->
      <control type="button" id="413" />  <!-- Delete -->
      <control type="button" id="414" />  <!-- Reset -->
      <control type="button" id="415" />  <!-- Close -->
    </control>

    <control type="textbox" id="6" />     <!-- description -->
  </controls>
</window>
```

Controls a template declares but the XML lacks are skipped and hidden — the window still opens, that control just never appears. (See [Troubleshooting](11-troubleshooting.md).)

---

## Asking about the editor from skin XML

While a window is open, these properties sit on `Window(home)`:

| Property | Value |
|---|---|
| `active_editor_name` | The `name` of the open window (the innermost one, when one editor opens another) |
| `current_mapping` | The session's mapping |
| `editor_label` | `System.CurrentWindow` as it read when the editor opened |

```
String.IsEqual(Window(home).Property(active_editor_name),menusettings)
String.IsEqual(Window(home).Property(current_mapping),shutdownmenu)
```

On close each goes back to what it was before the window opened (empty for a top-level window), once the window's close animation has ended, so a label reading them doesn't change as it fades out. When an editor is opened with `parent=`, its mapping property gets the parent id as a suffix — `current_mapping_<uuid>` — so inner and outer don't fight over the name. In a template that already has `{runtime_id}`, you can target the inner one directly:

```
String.IsEqual(Window(home).Property(current_mapping_{runtime_id}),tabs)
```

The settings window itself carries three properties, read with `Window.Property(...)` in its own XML:

| Property | Value |
|---|---|
| `page_changed` | `true` once the list's selection has moved to another entry and that entry's controls are shown; empty again as soon as focus reaches one of the controls, and while the controls are being changed |
| `page_locked` | `true` while the entry's page has no control focus can land on: every one is hidden, disabled (a choice with one option) or a label |
| `page_turning` | `true` while a refresh that shows or hides controls writes the labels and those controls. They are written back to back, but each label and visibility write waits for Kodi's once-a-frame slot for Python, so a long burst can straddle a frame and show a page half changed. Usually it is set and cleared within one frame and the skin never sees it |

A grouplist keeps its scroll position when its rows change, so after a long page the next one can open with its first rows out of view. Use `page_changed` in the list's `<onright>` to enter the controls at the first row after a change, and normally otherwise. `SetFocus` on a grouplist with nothing to focus takes focus off the list and gives it to nothing, so leave a locked page alone. From Copacetic, where 101 is the grouplist of controls:

```xml
<onright condition="String.IsEmpty(Window.Property(page_changed)) + String.IsEmpty(Window.Property(page_locked))">101</onright>
<onright condition="!String.IsEmpty(Window.Property(page_changed)) + String.IsEmpty(Window.Property(page_locked))">SetFocus(101)</onright>
<onright condition="!String.IsEmpty(Window.Property(page_changed)) + String.IsEmpty(Window.Property(page_locked))">Action(FirstPage)</onright>
```

To hide a half-changed page, fade the controls out at once while `page_turning` is set and back in after, for example on the group holding the grouplist:

```xml
<animation effect="fade" start="100" end="0" time="0" condition="!String.IsEmpty(Window.Property(page_turning))">Conditional</animation>
<animation effect="fade" start="0" end="100" time="300" condition="String.IsEmpty(Window.Property(page_turning))">Conditional</animation>
```

Each row also carries its resolved entry — metadata, stored values, and config defaults — as listitem properties, raw keys not display labels: `String.IsEqual(Container(100).ListItem.Property(layout),strip)`. Properties re-stamp on every edit, so conditions track the session live.

---

## On close

If the settings file changed, all builder outputs rebuild. `ReloadSkin()` follows only if that changed an output file (the outputs are includes, which Kodi reads only when it loads the skin), so changes show immediately. A change no output file reads closes without a reload, and its skin setting mirrors were already written as it was made: a visible condition follows at once, an include condition when its window next opens (Kodi loads a window again if one of its include conditions changed value). One exception: a hosted shell that is the active window again once the session has closed (entered during the rebuild) gets the reload anyway (see [the session gate](#the-contract)). Nested editors wait for the outermost one to close, so a whole session rebuilds once. Hosted sessions route their window exit before the rebuild, so the reload lands on the right window.