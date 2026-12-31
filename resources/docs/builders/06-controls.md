# Controls Builder

Controls templates define the settings UI: the rows in the left-hand list, and the controls on the right that edit whichever row is highlighted. Each control reads and writes one setting on the highlighted entry.

---

## Input

JSON files in `extras/templates/controls/`:

```json
{
  "mapping": "widgets",
  "controls": {
    "widget_layout": {
      "field": "layout",
      "id": 202,
      "control_type": "sliderex",
      "label": "Layout",
      "description": "Choose from available layouts."
    }
  }
}
```

The file's `mapping` names the mapping these controls edit. Each key under `controls` is the control's name; it only matters for `then` and `sibling_fields` (below), and names should be unique across the mappings one window loads.

| Field | Required | What it does |
|---|---|---|
| `control_type` | Yes | `listitem`, `button`, `sliderex`, `slider`, `radiobutton`, `edit`, `cycle`, `label`. Anything else is skipped. |
| `id` | Yes* | The control's ID in your window XML (*not for listitems). A control without one is skipped. |
| `field` | No | Which setting this control edits |
| `role` | No | `"item_picker"` or `"add_action"` — makes this the Add control, see below |
| `label`, `label2` | No | Text. Supports `{tokens}` and `$LOCALIZE[]` anywhere in the text; a value that then starts with `$` (`$INFO[]`) is resolved by Kodi. |
| `description` | No | Help text shown at the bottom of the window |
| `icon` | No | Row icon (listitems only) |
| `visible` | No | Show/hide condition, re-checked as the user moves and edits |
| `onclick` | No | What a button does — see [Onclick](#onclick) |
| `templates_from` | No | Mappings this control is filed under, in place of the file's `mapping` (a name or a list) — as for [configs](05-configs.md#one-definition-several-mappings). Copacetic's `widget_size` and `widget_rows` serve widgets and search. |

The allowed values for a `field` come from the mapping's `config_fields` — the control just names the field. (See [One setting, four names](00-quickstart.md#one-setting-four-names) if that chain is fuzzy.)

**label2 defaults.** Controls with a `field` show their current value as label2 (the config's display label when it has one); the Add control (field-less, with a `role`) shows the highlighted entry's identity. Field-less controls *without* a role — plain navigation buttons — default to an empty label2. Declaring `"label2"` on the control (including `""`) overrides all of this.

### Tokens in the editor

`label`, `label2`, `description`, `icon`, `visible`, an onclick `action` and the `confirm` texts fill their `{tokens}` from the highlighted entry when the window draws them. Available: the entry's resolved fields (stored values, config defaults, string metadata), the mapping's `key` placeholder, all of the item's metadata, `{mapping}` (the mapping name) and `{index}` — here the entry's 0-based position in the settings file, not the build-time `{index}`. A field missing from the highlighted entry falls back to the first other entry in the mapping that has it.

A stored value is text, never a template: a folder named `Films {2020}` shows as it is, through a `{token}`, as a control's label2 or in an `edit` control. The one exception is the label2 of a field with a config: its value is one of the config's items, which can carry `{tokens}`, and those are filled. A `listitem`'s `label`, `icon` and `description` come from the template only: a stored value reaches the row through a `{token}`, so it is shown as typed, and an `icon` or `description` the template doesn't set is empty.

Before the tokens are filled, each `$LOCALIZE[id]` in `label`, `label2`, `description`, `icon` and the `confirm` texts is replaced with its string. So a translated string can carry `{tokens}` of its own, for example a skin string `Delete {label}?`. After the tokens are filled, a `$LOCALIZE[id]` a token brought in (a stored label, say) is replaced the same way, and a value that starts with `$` is resolved by Kodi.

Editor tokens are plain `{name}` lookups. Maths, `{@mapping:item.field}` and nested tokens don't work here. If any token in a string is unknown, the whole string is used unchanged.

---

## Control types

### `listitem` — the rows

Not interactive itself; it describes the rows in the left-hand list. One template covers every row — the editor makes one row per entry and fills the tokens per entry. Use one `listitem` per mapping. It reads `label`, `icon` and `description` (shown when the focused control has no description of its own, for example on the list):

```json
"content_type_item": {
  "control_type": "listitem",
  "label": "{content_type}",
  "icon": "icons/{content_type}.png",
  "description": "Configure view settings for {content_type}."
}
```

In editable lists, label and icon usually come from stored settings so the user can set their own:

```json
"widget_{index}": {
  "control_type": "listitem",
  "label": "{label}",
  "icon": "{icon}",
  "description": "Select widget to configure."
}
```

Each row also gets the entry's resolved string fields as list item properties (raw values, not display labels), plus `content_id` holding the entry's `runtime_id`: `Container(100).ListItem.Property(layout)`.

### `button`

Runs its `onclick` when pressed, and writes the result to its `field`:

```json
"widget_icon": {
  "field": "icon",
  "id": 201,
  "control_type": "button",
  "label": "Icon",
  "onclick": { "type": "browse_image", "folder": "special://skin/media/icons/genres/" }
}
```

### `sliderex` — slider with a label

Kodi sliders can't show text, so this pairs a slider with a button: the button shows the name and current value, the slider takes left/right, select flips focus between them. A mouse click on the slider sets the value where it lands, saves it and moves focus to the button. **The button's ID is the slider's ID with a `0` on the end** (202 → 2020). Your window XML must follow this.

```json
"widget_layout": { "field": "layout", "id": 202, "control_type": "sliderex", "label": "Layout" }
```

### `radiobutton` — on/off

Shows as selected when the stored value is `true`. Selecting it writes the first allowed value; deselecting it writes the second — so give its config `items` with `true` first and `false` second. Disables itself when filtering leaves only one option.

```json
"art_clearlogo": {
  "field": "art_clearlogo",
  "id": 203,
  "control_type": "radiobutton",
  "visible": "In({content_type}, [movies, sets, tvshows, artists])",
  "label": "$LOCALIZE[31443]"
}
```

### `label` — a title among the rows

Text that can't take focus, for naming a group of rows. It has no `field` or `onclick`: the helper sets its `label` and shows or hides it by `visible`, so give it the same rule as the rows it heads. A grouplist's up and down moves pass through it, as long as the XML control has an ID.

```json
"title_music": {
  "id": 230,
  "control_type": "label",
  "visible": "equals({settings_category}, player)",
  "label": "$LOCALIZE[249]"
}
```

### `edit` — free text

Kodi keyboard input; saves on select, or when the user moves away or presses Back or Previous Menu (Esc on a keyboard). `label` is passed to the control as its label. Shows the stored value, or the item's metadata value for the field when nothing is stored:

```json
"widget_label": {
  "field": "label",
  "id": 206,
  "control_type": "edit",
  "label": "Widget name",
  "visible": "In({widget_preset}, [custom, drilldown, group])"
}
```

With `"plain_text": true`, only letters, digits and spaces are kept, in any alphabet; anything else is dropped before saving and the field shows what was kept. Use it for text that goes into XML actions or paths unescaped, such as an on-screen key's value.

### `cycle` — step through values

Each press moves to the next allowed value, wrapping at the end. For short lists where a slider is overkill. Disables itself below two options.

```json
"widget_sortorder": {
  "field": "sortorder",
  "id": 208,
  "control_type": "cycle",
  "label": "Sort order",
  "visible": "In({widget_preset}, [custom])"
}
```

An optional `ask` puts a yes/no dialog in front of one value. When a press would land
on that value, Yes writes it and No (or cancel) passes over it to the next one. An
`onclick` runs after either.

| Key | Accepted values | Default | What it does |
|---|---|---|---|
| `value` | one of the control's allowed values | — | The value to ask about |
| `heading`, `message` | text; `{tokens}` and `$LOCALIZE[]` work | empty | The dialog's heading and message |

```json
"ask": { "value": "glow", "heading": "$LOCALIZE[31022]", "message": "$LOCALIZE[31024]" }
```

---

## The Add control: `item_picker` and `add_action`

Give exactly one control a `role` and the window becomes an **editable list**: the Add / Move / Delete buttons attach and the user manages the entries. No role anywhere → fixed list: the addon never attaches the mutation buttons. It doesn't hide them either, so leave them out of that window's XML, or hide them yourself. With a role, the window must have all four. Reset and Close aren't part of this — they're optional, and work in every window that has them (see [Runtime State → window XML](09-runtime-state.md#what-your-window-xml-must-contain)).

The role also decides what pressing **Add** does. Two flavours:

### `item_picker` — "which kind?"

Adding means picking one of your presets: the mapping's items, or the onclick's own `items` list if it has one. Each is shown with its config label, else its metadata `label`, else its name with `_` replaced by spaces in title case. Copacetic's widget editor:

```json
"widget_preset": {
  "role": "item_picker",
  "id": 200,
  "control_type": "button",
  "onclick": { "type": "select", "heading": "Choose widget" },
  "label": "Change type"
}
```

Add opens the picker; the new entry is created from the chosen preset's metadata. Pressing the same control on an *existing* entry changes its preset: the entry is rebuilt from the new preset, keeping only its `runtime_id` and `parent`. Every other stored setting is dropped, so all settings go back to the new preset's defaults. Picking the same preset again does nothing.

### `add_action` — "do what?"

Adding means running one dialog whose result *is* the entry. The new entry is always created as the mapping's `custom` item, so the mapping needs an item named `custom`. The dialog's result is then written like a normal press of the control. Copacetic's menu editor — there are no menu presets; adding a menu item means browsing to what it should do:

```json
"menu_action": {
  "field": "action",
  "role": "add_action",
  "id": 201,
  "control_type": "button",
  "label": "Shortcut",
  "onclick": {
    "type": "browse_content",
    "heading": "Select shortcut",
    "mode": "menu",
    "result_field": "action",
    "sibling_fields": { "label": "menu_label", "icon": "menu_icon" }
  }
}
```

Either way the dialog runs **before** anything is written — cancel and nothing changes.

---

## Onclick

A button's `onclick` names an action `type` plus options. Types are not case-sensitive; `browsesingle`, `browsemultiple` and `browseimage` are accepted spellings, and an unknown type runs `action` like `custom`. A dialog that returns an index (`select`) writes the matching value, one that returns several (`multiselect`) writes them joined; cancelling writes nothing.

| Type | What happens |
|---|---|
| `select` | Choice dialog over the control's allowed values (shown with their labels) |
| `multiselect` | Kodi's multi-select dialog over the allowed values, the stored ones ticked; writes the picks in the values' order joined by the config's `separator`, or `empty` when none is ticked. The control's label2 lists their labels, comma-separated. Give the field's config a `separator` (see [Configs](05-configs.md)), or the joined value isn't one of its items and resolves to the default. |
| `confirm` | Radiobutton and cycle only. Yes/no dialog (`heading`, `message`) that gates the control's own write: Yes → write, then the `yes` action list; No/cancel → nothing written, the `no` list runs if declared. With a `condition` (Rule Engine, against the highlighted entry), the dialog only appears when it is true; otherwise the write just happens. |
| `browse_content` | The addon's content browser — returns a path plus extras (label, icon, target, …). `mode`: `widget` (default) or `menu`, which adds menu shortcuts and also returns `type`, `window`, `action`, `update` and a `visible`, empty except for a PVR window (below). A stored field beats the mapping's metadata, so mapping `visible` in `sibling_fields` clears a built-in entry's own visible condition when the entry is pointed somewhere else (a Movies entry repointed to the TV guide no longer hides without a film library). Picking the entry's own target again (the control's field equal to the metadata's, an action compared as Kodi reads it, so `Quit` matches `Quit()`) stores no empty sibling the metadata sets and removes one stored before, so the built-in keeps its condition: Reboot re-picked under Kodi commands still hides where `System.CanReboot` is false. A shutdown menu editor that borrows the main menu's controls (`controls_from`) gets the same. `target` is the window the path opens in, lower case: `videos`, `music`, `programs`, `pictures` or `games`. A path picked under one of the *Add-ons* sources whose own type can't be told from the path (a `plugin://` path) takes that source's: it opens in that source's window (a plugin under *Game add-ons* gives `games`, one under *Program add-ons* `programs`), its `type` in `menu` mode is that source's type (`video`, `music`, `programs`, `pictures` or `games`), and its icon is Kodi's for that kind of add-on (`DefaultAddonVideo.png`, `DefaultAddonMusic.png`, `DefaultAddonProgram.png`, `DefaultAddonPicture.png`, `DefaultAddonGame.png`). A path with a type of its own (a library path, say) keeps it. A standalone game listed under *Game add-ons* (`game://<add-on id>`) is offered only in `menu` mode, as a `command` whose `action` is `PlayMedia("game://<add-on id>")`. A script add-on listed under an add-on source (`script://<add-on id>`) is offered the same way, as a `command` whose `action` is `RunScript("<add-on id>")`, with `DefaultAddonProgram.png` as its icon. **Favourites** (`menu` mode) lists Kodi's favourites as Kodi loads them, from `special://xbmc/system/favourites.xml` then `special://profile/favourites.xml`, read as Kodi reads them (a repeated one once, one without a `name` left out; a hand-edited file's bare `&` escaped and a byte that isn't UTF-8 replaced, rather than the file dropped), and gives each as a `command` whose `action` is the favourite's whole action exactly as the file holds it, which is what Kodi runs when the favourite is clicked: `PlayMedia(…)`, `ActivateWindow(10025,"<path>",return)` (a window by its id, a skin's own window too), `RunAddon(…)`, `ShowPicture(…)`, `RunPlugin(…)`, `RunScript(…)` with its arguments, `StartAndroidActivity(…)` with its intent, and any other builtin. Its icon is the favourite's `thumb`, else `DefaultFavourites.png`. Only the favourites Kodi's `Favourites.GetFavourites` also lists are offered, matched on title, thumb, type and the path it gives (its parameters read exactly as Kodi reads them), so one on a locked media source stays hidden while the master lock is on; where the file holds more favourites alike than Kodi lists (two with the same title and thumb and no path, such as a locked `ShowPicture` and a `RunAddon`), all of them stay hidden, since which one Kodi hid can't be told; and one Kodi can't parse (a builtin with no parameters) is left out, as Kodi does, without hiding one alike that Kodi lists. A tab or line break in a `name` or `thumb` is kept, as Kodi's parser keeps it (an XML parser would make it a space). A hand-edited file that Kodi's parser accepts but a strict XML parser rejects (a raw `<` in a value, attributes with no space between them) offers none of that file's favourites; Kodi's own save never writes these. If `Favourites.GetFavourites` fails, a warning is logged and every favourite in the file is offered, except under the master lock, where none is (a locked one couldn't be told apart). In `menu` mode the video and music libraries also list **Playlists**, a target that opens the playlists folder in Kodi's own window, where its add items are (New smart playlist, and New playlist for music). When `sibling_fields` maps `item_type`, it also returns the plural type of the items the path lists (`albums`, `movies`; `mixed` when they hold more than one type, such as In progress; else `unknown`), read from one short listing; `depth: 1` reads it inside the first folder instead, for widgets that show a level below their path. `db_paths: true` saves a library node that only groups (a `type="filter"` node with a `<group>` and no `<rule>`, `<order>` or `<limit>`, such as Kodi's Movies → Genres) as the database list Kodi reads for it, `videodb://movies/genres/` for `library://video/movies/genres.xml/` and `musicdb://genres/` for `library://music/genres.xml/`, so a scan number can follow it: Kodi reads no `?` options on a `library://` path. The node is read as Kodi finds it: the profile's own `library/video/` or `library/music/` folder whole if it has one (the master's, for a profile that shares the master's library), else Kodi's `system/library/`. It is read once, when picked: after editing a node, pick the content again. A node gated by anything but its own library's `Library.HasContent(…)` (`Movies`, `TVShows`, `MusicVideos` or `Music`; not `MovieSets`, which is false while every set holds one movie, so Kodi's Movies → Sets stays a node), a mixed group, a group its database folder doesn't list, a missing node and every other path are kept as they are. The node sorted its list by label and the database list comes in database order, so the skin sorts it (`sortby="label"`). The items are the node's, except that a `musicdb://` list gives each item with no art an icon the node didn't: `DefaultMusicArtists.png` on a genre, role or source, `DefaultMusicAlbums.png` on a year or original year. The top list offers the Video library, Video playlists, Music library and Music playlists first. In `widget` mode, `pictures: true` adds **Pictures** after them: the profile's picture sources (Kodi's `Files.GetSources`), so a plain picture folder can be picked, e.g. for a slideshow (`target` `pictures`). In `menu` mode **Media sources** sits there instead: Videos, Music or Pictures, then that media's sources, and a folder picked in one opens in that media's window (`type` `video`, `music` or `pictures`; Kodi's icon for the type). Sources list folders only (not playlists); with no sources, or a folder Kodi can't list (a share that's asleep or not shared), a notification says so and nothing is saved. **Custom path…** in `menu` mode keeps a typed action as a `command` and a path with a type of its own (`videodb://…`) as it is; a path with none (a folder: `smb://…`, `/storage/…`, `D:\…`, or a plugin) asks Videos, Music or Pictures, the window it opens in. `pvr: true` adds **TV** and **Radio** after them (JSON-RPC can't list `pvr://`, so both are fixed lists). In `menu` mode each offers Kodi's five windows of its kind (Guide, Channels, Recordings, Timers, Search) as a `command`, `ActivateWindow(TVGuide)` and so on, with Kodi's `DefaultPVR…` icon and the `visible` `System.HasPVRAddon + !Window.IsActive(<window>)`: the entry hides without an enabled PVR client, which Kodi knows from start-up, and inside the window it opens. Any command that opens a PVR window by name gets the same `visible`, a typed one too. In `widget` mode each offers six rows: the categories (`pvr://tv/`), recent recordings, recently played channels, all channels, upcoming timers and saved searches, each also returning the `sortby` and `sortorder` it reads best in (date, newest first, for recordings) for `sibling_fields` to map. Any other pick for a row whose stored path is a `pvr://` one returns both as null, and a null sibling is removed, so the row takes its default sort again rather than keeping the PVR row's. In `widget` mode an add-on's list (`plugin://`) always returns `userpreference` and `ascending` as `sortby` and `sortorder`, so the row keeps the add-on's own order (Popular, Trending); a pick that leaves one returns both as null. A `pvr://` path, picked or typed, opens in its PVR window (`target` `tvrecordings`, `radiotimerrules` …; the categories and channel lists `tvchannels`), and in `menu` mode its `visible` is `System.HasPVRAddon`. |
| `browse_folders` | A three-row list: None (writes an empty value), Browse…, which walks the profile's video sources and adds the folder picked to the value, and Edit, the keyboard filled with the value. The value is what the `folders` param of the helper's video rows reads: parts of folder paths, `;`-separated, a picked one from its server's name (`nas/media/kids movies/`). A `\`, `%`, `;`, `"`, `\|` or `=` in a picked path is written as `_`, which matches any character. |
| `browse_image` | A list of the pictures in `folder` (required), each shown with its picture, under a first row that opens Kodi's image browser at the first folder. With no pictures to list, that browser opens straight away. A picture in the skin's `media` folder is saved as a path relative to it. For a folder under the skin's `media` folder, the loose pictures and those packed in the skin's `Textures.xbt` are listed together, so one loose picture doesn't hide the packed ones; a picture in both is listed once. |
| `browse` / `browse_single` / `browse_multiple` | Kodi's file browsers. `browseType`: `directories`, `files`, `images` or `writeable` (default `directories` for `browse`, `files` for the others). Kodi's dialog returns `default` when cancelled; `browse` and `browse_single` take that as a cancel and write nothing (so picking exactly `default` does nothing either). A multiple pick (`browse_multiple`, or `browse` with `enableMultiple`) cancelled returns an empty list, which writes nothing too. A multiple pick needs `browseType` `files` or `images`: Kodi can't pick several folders, so with `directories` or `writeable` it raises an error before the dialog opens (`browse` with `enableMultiple` defaults to `directories`, so set it). |
| `input` / `numeric` | Keyboard / number entry |
| `colorpicker` | Kodi's colour picker |
| `custom` | Run a Kodi builtin from `action`. Tokens fill from the highlighted entry, so `parent={runtime_id}` works. |
| `runtime_script` | Run a helper script action from `action` (bare name, e.g. `delete_orphans`), with optional `kwargs`. An unknown name does nothing. For actions that **mutate runtime state**: runs in-process and synchronously, then the session resyncs from disk — list, selection, and handlers all adopt whatever the action wrote. |

**Onclick on value controls.** Radiobuttons and cycles accept an `onclick` too,
Kodi-style. An ordinary type runs *after* the control's own write; `confirm` is
the one exception — it runs before and can cancel it. `yes`/`no` take lists of
ordinary onclick objects (same vocabulary, results discarded — they're side
effects, not writes).

### `runtime_script` vs `custom`

Both can trigger helper actions, but they declare different execution
contracts — pick by what the action *does*, not by preference:

- **`runtime_script`** — the action mutates runtime state. It runs on the session's
  thread against current disk state (editor writes are immediate, so disk is
  the truth), and the resync afterwards is one shared path everywhere the
  onclick vocabulary is accepted: buttons and `confirm` `yes`/`no` lists
  alike. The list redraw is unconditional — deterministic runtime_ids mean a
  reseed can change every value without changing a single key. Selection
  survives when its entry still exists; a wholesale reseed re-anchors to the
  top. If the action's own dialog is cancelled, nothing is written and the
  resync is a harmless redraw.

- **`custom`** — fire-and-forget Kodi builtins, and the *only* correct choice
  for actions that need their own interpreter: `dynamic_settings_window`
  buttons must stay `custom`, because opening a modal in-process would nest
  `doModal` on the handler callback thread — the exact hazard `RunScript`
  exists to avoid.

A `custom` `RunScript` that mutates runtime state is a race against the open
session and will surface as stale lists, skipped rebuilds, or partial
clobbers. If you find one, migrate it:

```json
{ "type": "custom", "action": "RunScript(script.copacetic.helper,action=delete_orphans,child_mapping=widgets,require_parent=true)" }
```

becomes

```json
{ "type": "runtime_script", "action": "delete_orphans", "kwargs": { "child_mapping": "widgets", "require_parent": "true" } }
```

Keep `kwargs` values as strings for `RunScript` parity — actions parse string
parameters either way.

Options the dialogs read, beyond `heading`:

| Option | Used by | What it does |
|---|---|---|
| `items` | `select`, `multiselect` | Values to offer instead of the control's allowed values |
| `preselect` | `select` | Starting index. Default: the current value. |
| `autoclose`, `useDetails` | `select`, `multiselect` | Passed to Kodi's select dialog |
| `empty` | `multiselect` | A value left out of the list and stored when nothing is ticked, e.g. `none` |
| `default` | `input`, `numeric`, `colorpicker`, browse types | Starting value |
| `clearable` | `browse_single`, `browse_content`, `input` | `true` puts **None** at the top of the picker, which writes an empty value, as if never set (siblings keep theirs). The cursor starts below it. `browse_single` then shows a two-row list, None and Browse…, before Kodi's browser; `input` shows None and Edit, and Edit opens the keyboard filled with the current value (an emptied keyboard writes nothing, as Kodi's cancel also returns empty: None clears). Cancel still writes nothing. |
| `shares`, `mask`, `useThumbs`, `treatAsFolder`, `enableMultiple` | browse types | Passed to Kodi's browse dialog (`shares` default `files`) |
| `folder` | `browse_image` | A folder, or a list of them, whose pictures are listed; Kodi's image browser opens in the first |
| `mode`, `pictures`, `pvr`, `depth`, `db_paths`, `result_field`, `sibling_fields` | `browse_content` | See above and below |
| `kwargs` | `runtime_script` | Parameters for the action |
| `hide_playlists` | `browse_content` | A list of playlist paths, as Kodi lists them (`special://skin/extras/playlists/empty.xsp`), never offered under **Video playlists** or **Music playlists**: a placeholder or a playlist the skin only uses itself. Their **Skin playlists** walks `special://skin/playlists/` and `special://skin/extras/` (a folder the skin lacks is skipped, so Kodi logs no error) and offers each `.m3u` and `.m3u8` and the smart playlists whose `type` Kodi counts as that media: `movies`, `tvshows`, `episodes`, `musicvideos` for video; `artists`, `albums`, `songs` for music; `mixed` for both. The type is read as Kodi loads it: the root tag in any case, no `type` as `songs`, the old `music` as `songs` and `video` as `musicvideos` (a file it can't read is left out). **My playlists** lists the profile's folder whole. |
| `shortcuts` | `browse_content` | Menu mode: the skin's own windows and commands, listed first under **Common**, each `{ "label", "action", "icon" }`, all three required (the label may be `$LOCALIZE[…]`), for example `[{ "label": "$LOCALIZE[137]", "action": "ActivateWindow(1120)", "icon": "DefaultAddonsSearch.png" }]`: a window only the skin has, such as its search window, which the helper's own list of Kodi windows can't name. A pick is stored as a command, like the rest of Common. |
| `then` | `item_picker` | See below |

The most useful:

**`result_field`** — which part of a `browse_content` result this control's own field gets (default: the path).

**`sibling_fields`** — send other parts of the result to other fields in the same go:

```json
"sibling_fields": { "label": "widget_label", "target": "target" }
```

The browse result's label lands on the field behind the `widget_label` control; its target lands on the entry's `target` field. One dialog, several fields filled.

**`then`** (item_picker only) — chain a second dialog for certain picks during Add:

```json
"onclick": {
  "type": "select",
  "heading": "Choose widget",
  "then": { "custom": "widget_content" }
}
```

Picking `custom` while adding runs the `widget_content` browse dialog before the entry is created — so a new custom widget never arrives with an empty content path. Cancel the second dialog and the whole add is cancelled.

---

## Visibility

`visible` uses the [Rule Engine](08-rule-engine.md) and re-checks live, so controls can react to the highlighted entry's other settings:

```json
"visible": "In({widget_preset}, [custom, drilldown]) + not equals({layout}, marquee)"
```

Tokens fill in as described in [Tokens in the editor](#tokens-in-the-editor). Use `xml(...)` for live Kodi state — on its own, or in square brackets to combine it with other parts ([Rule Engine → Live Kodi state](08-rule-engine.md#live-kodi-state-xml)). For example, only showing a control when the window is editing a particular mapping:

```json
"visible": "xml(String.IsEqual(Window(home).Property(current_mapping),mainmenu))"
```

In a window opened with `parent=`, the property is `current_mapping_<parent runtime_id>` instead — see [Runtime State → Asking about the editor](09-runtime-state.md#asking-about-the-editor-from-skin-xml).

---

## Next

- [Includes](07-includes.md) — turning the entries these controls edit into skin XML
