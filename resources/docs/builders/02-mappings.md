# Mappings

A mapping is a named list plus what each item on it knows about itself. Every builder input names the mapping it loops over.

> Reference doc. For a worked example, start with the [Quickstart](00-quickstart.md).

---

## Where they live

Mappings come from your skin: `extras/templates/mappings/*.json`. The addon ships one, [`music_genres`](#music_genres--the-helpers-genre-buckets), which a skin mapping of that name replaces. Each file is an object of mapping name → definition, and a file can hold several mappings. If two files define the same name, the file that sorts last wins.

```json
{
  "widgets": {
    "mode": "dynamic",
    "parent_mapping": "mainmenu",
    "items": ["next_up", "in_progress", "latest_movies", "custom", "..."],
    "placeholders": { "key": "widget_preset" },
    "default_order": ["random_movies", "latest_movies", "random_tvshows", "latest_tvshows"],
    "config_fields": { "..." },
    "metadata": { "..." }
  }
}
```

| Field | Required | What it does |
|---|---|---|
| `items` | Yes | The values to loop over |
| `placeholders` | Yes | What to call the `{token}` for each value: `key`, plus `value` for a dict of lists |
| `mode` | No | `"dynamic"` = this mapping gets entries in the settings file. Default `"static"` = loop values only. See [Overview](01-overview.md#the-three-kinds-of-mapping). |
| `default_order` | No | Which items get entries when the settings file is first created, in order. Defaults to all of `items`. |
| `config_fields` | No | Which settings entries have, and which config governs each — see below |
| `metadata` | No | Facts about each item, usable as `{tokens}` |
| `tokens` | No | Shared snippets filled into every template that expands with this mapping — see below |
| `parent_mapping` | No | Which mapping's entries own this one's — see [Includes → Parent and child lists](07-includes.md#parent-and-child-lists) |
| `seed_with_parent` | No | `true`: a parent entry added or re-preset with no children here gets the items whose metadata `parent` names its item — see [Parent and child lists](07-includes.md#parent-and-child-lists) |
| `skin_mirrors` | No | Field → skin-setting pairs kept in sync so skin XML can read a runtime value — see below |

---

## `items`

**Flat list** — one loop pass per item:

```json
"items": ["next_up", "in_progress"],
"placeholders": { "key": "widget_preset" }
```

Each pass gets `{widget_preset}` set to the item name.

**Dict of lists** — a two-level loop:

```json
"items": { "videos": ["movies", "tvshows"], "music": ["albums"] },
"placeholders": { "key": "window", "value": "content_type" }
```

Each pass gets both `{window}` and `{content_type}`, and the metadata of both the outer and the inner item. For dynamic mappings, use a flat list and put the grouping in metadata: entries are created from the item names, and a dynamic pass only fills the `key` placeholder. Copacetic's `content_types` mapping tags each type with its `window` this way.

Every pass also gets `{count}`, `{is_first}`, `{is_last}`, `{instance}`, `{parent_instance}` — see [Overview → Placeholders](01-overview.md#placeholders).

---

## `metadata` — what each item knows

Facts attached to specific items. During that item's loop pass, they're all available as `{tokens}`:

```json
"metadata": {
  "latest_movies": {
    "label": "$LOCALIZE[31202]",
    "target": "videos",
    "content": "videodb://movies/titles/",
    "icon": "icons/Ticket.png",
    "parent": "movies"
  },
  "custom": { "label": "$LOCALIZE[31210]", "content": "" }
}
```

This is what lets one includes template produce different output per item — each widget preset brings its own content path, label, and icon.

The `custom` preset is nearly empty on purpose. The user fills in `content` and `label` through the editor.

**Special fields.** Four metadata fields mean something to the addon. `parent` names an item in the `parent_mapping` — see [Parent and child lists](07-includes.md#parent-and-child-lists). `xsp` holds a smart-playlist dict that becomes the `{xsp}` token — see [Includes → What the tokens are](07-includes.md#what-the-tokens-are). `also` gives the item more than one loop pass, and `filter` leaves the item out while it is false — see below.

**`also` — one item, more than one pass.** A list of field sets. The item gets its own pass, then one more per set, with that set's fields over the item's and everything else the same: for a dynamic mapping, the entry's stored settings and its `{index}`. Use it when one settings entry has to feed names that another field keys. Copacetic's `games` content type belongs to the Games window, and also covers two add-ons' listings in Programs:

```json
"games": {
  "window": "games",
  "match": "String.StartsWith(Container.FolderPath,plugin://)",
  "also": [ { "window": "programs", "match": "String.StartsWith(Container.FolderPath,plugin://plugin.program.akl)" } ]
}
```

A template named `layout_{item}_visible_{window}` then adds the entry's choice to both `…_games` and `…_programs`, each with its own `match`. The extra passes exist only while templates expand: the settings file and the editor still have one entry. They count as passes for `{count}`, `{is_first}`, `{is_last}` and `{instance}`.

**`filter` — an item that depends on a setting.** A condition, as a template's `filter`, on a dynamic mapping's item. While it is false the item's row isn't built, `{index}` leaves no gap for it, and the settings window neither lists nor offers it. The row stays in the settings file with its choices, so it returns to its place when the condition is true. The condition may hold `{@mapping:item.field}` reaches but no other token. Copacetic's Search has a Top results row only without on-screen keys:

```json
"best": { "label": "$LOCALIZE[31055]", "filter": "equals({@copacetic:search.search_optimise}, keyboard)" }
```

**A field only some items carry.** A template that reads a field not every item has marks it optional, `{name?}`: it is empty for the items without it. Unmarked, the first item without it stops the build (`unknown token '{xsp}' in 'widgets_containers' (mapping 'widgets')`), so a misspelling can't pass as a missing field.

**Strings vs everything else.** Only string values can end up on settings-file entries and be edited. Dicts, lists, and numbers stay in the mapping — the builders can still use them (an `xsp` smart-playlist dict becomes the `{xsp}` token, for example), but they never appear in the settings file. So: user-editable → make it a string, even if just `""`.

---

## `tokens` — shared snippets for borrowing templates

Where `metadata` attaches facts to *items*, `tokens` attaches them to the *mapping itself* — one set of text snippets filled into every template that expands with this mapping: templates in files that name it, and templates that borrow it via [`templates_from`](03-variables.md#templates_from--one-template-several-mappings).

Use them when two mappings need the same template but speak different Kodi grammar. Widgets and search both have focus and paging — but the conditions differ:

```json
"widgets": {
  "tokens": {
    "scope": "widgets",
    "scope_filter": "In({widget_preset}, [drilldown, group])",
    "focus": "Control.HasFocus({index}) | Control.HasFocus({index}0)",
    "onnext": "Container({index}).OnNext | Container({index}0).OnNext"
  }
}
```

A template that writes `{focus}` gets the right grammar for whichever mapping it's expanding for. Tokens can contain other placeholders (`{index}` here) — those resolve on each loop pass as usual.

**Every token must resolve on every pass.** All of a mapping's tokens are rendered for every pass of every template that uses the mapping — not just the tokens a template mentions — and an unknown placeholder inside a token stops the build. So if a token uses `{index}`, every template on a static mapping must declare `index` (dynamic mappings always have `{index}`). Tokens are rendered before `range`, `items` and `items_from` are applied, so a token can't use `{range}`, `{item}` or a borrowed mapping's names.

Tokens are rendered against each pass before they're added to it, so anything they contain resolves per pass — including `{@mapping:{item}.field}` reaches. The widgets mapping reads its slot count from the views mapping this way: `"slot_range": "{@views:{layout}.slot_range}"`, filled per entry from that entry's `layout`. They sit *under* the pass's own values: an item's metadata or an entry field of the same name wins over a token.

**Standing in for another mapping's placeholder.** A token named after a placeholder the template expects — but this mapping's passes don't supply — fills it. In Copacetic, the `views` mapping (key `layout`) declares `"region": "views"` as a token; any `…_{region}` template borrowed by views then expands all eight view containers under the single name `…_views`, and an `append` rule ORs them into one rollup. That's how `container_hasfocus_views` is `Control.HasFocus(50) | … | Control.HasFocus(57)` from the same template that gives secondary and each widget their own expression.

**Splice fields.** Metadata is plain text, so a field can carry a fragment meant for concatenation — `"visible_extra": " + !Container.Content(genres)"` on the list view, `""` on the rest — and the template writes `{hasfocus}{visible_extra}`. Leading operator and space live in the field; empty means nothing added.

**Documenting a template.** Builders ignore keys they don't know, so a `"note"` string on a template is the place to record why a rule is shaped the way it is.

**Safe to drop anywhere in a condition.** A token whose value contains a top-level `|` or `+` is automatically wrapped in `[...]` when substituted, so `!{focus}` or `{focus} + {onnext}` can't change meaning through operator precedence. Already-bracketed values pass through untouched.

**tokens vs metadata:** tokens vary by *mapping* ("how widgets talk" vs "how search talks"); metadata keys vary by *item* ("what next_up knows"). A borrowing template sees the mapping's tokens; an item's loop pass sees that item's metadata. Both are just `{placeholders}` by the time your template uses them.

---

## `config_fields` — the settings each entry has

Names the settings, and points each at the config that decides its allowed values:

```json
"config_fields": {
  "global": {
    "layout": "{widget_preset}_layout",
    "art": "{widget_preset}_art"
  },
  "custom": {
    "sortby": "sortby",
    "sortorder": "sortorder"
  }
}
```

`global` = every entry has these. A per-item section = only that item has these. So a `next_up` entry has layout and art; a `custom` entry has all four. Anything not listed doesn't exist as a setting.

The `{widget_preset}` token in a config name is filled with the entry's item name — so `layout` on a `next_up` entry uses config `next_up_layout`.

**Placeholder in the name, or not?** A config name containing the token gets resolved separately per item (each preset filters its layouts differently). A plain name is one shared config (there's only one `sortorder`). More in [Configs](05-configs.md#one-config-per-item-or-one-shared).

### The three kinds of setting

- **Fixed by you** — plain metadata (`target`, `content`, `icon` on the built-in presets). Read from the mapping every time, not stored on the entry; the editor leaves them alone unless you bind a control to them. Once a control writes the field, the stored value wins over the metadata.
- **Picked from a list** — declared in `config_fields`, the user chooses from the config's allowed values (`layout`, `art`).
- **Typed or browsed** — bound to a control but with no config: the user enters whatever they want (`content` and `label` on the custom widget).

The same name can be different kinds per item: `label` is fixed for built-in presets and typed for `custom`, just because the edit control is only visible there.

---

## `skin_mirrors` — let skin XML read a runtime value

Runtime values live in the settings file, which skin XML can't read. When a visibility condition outside the editor needs one — a mapping-wide flag like `widgets_per_menu` gating which widget includes show — declare a mirror:

```json
"skin_mirrors": { "widgets_per_menu": "widgets_per_menu" }
```

Field name on the left, Kodi skin-setting name on the right. The addon keeps the skin setting matched to the runtime value:

- **On every write** to the settings file, all declared mirrors re-sync.
- **On boot**, mirrors are reconciled against the file — this covers edits the live sync never saw (restored backups, wiped settings). It runs at every build check (start-up, a switch into the skin, a skin update), so a field added to a mapping later reaches its skin setting with its config default there, before the editor is ever opened.
- Writes are idempotent: nothing touches Kodi unless the value actually changed.

The value is read *resolved* — the stored value, or the config default when the user hasn't touched it. The first entry carrying the field wins, so declare mirrors for single-entry semantics (mapping-wide flags), not per-entry values.

**How to read it from XML** depends on the value's shape:

| Runtime value | Written via | Read with |
|---|---|---|
| `"true"` / `"false"` (or bool) | `Skin.SetBool` / `Skin.Reset` | `Skin.HasSetting(name)` |
| anything else | `Skin.SetString` | `Skin.String(name,value)` / `Skin.String(name)` |

**A choice of one from many** is one field mirrored as a string, not a family of bools set with `Skin.SelectBool`: a mirror keeps one field in one skin setting. Give the field a config with one item per choice and a `select` button (see [Onclick](06-controls.md#onclick)), then test each value. Copacetic's age rating flags work this way:

```json
"rating_system": {
  "items": { "BBFC": "$LOCALIZE[31940]", "MPAA": "$LOCALIZE[31941]", "ACB": "$LOCALIZE[31943]" },
  "defaults": { "*": "BBFC" }
}
```

```xml
<value condition="Skin.String(rating_system,ACB)">$VAR[texture_mpaa_ACB]</value>
```

Kodi compares `Skin.String(name,value)` without regard to case. A skin that used to keep the choice in bools starts from the config default once, since the old bools aren't read.

A string is written whole, so commas, spaces, quotes and backslashes in it are kept (a path such as `special://profile/playlists/video/Fanart, mix.xsp` reads back as it is). An empty value clears the skin string.

**One direction only.** The runtime value is the source of truth and the mirror is a projection of it. Never write the skin setting from XML — `Skin.ToggleSetting` on a mirrored name will be silently overwritten on the next sync. If the user should change the value, give them an editor control for the field; the mirror follows.

---

## `default_order`

Which items get entries when the settings file is first created (or the mapping is first added to it, or reset), and in what order. Entries store only their identity at that point — every setting shows its config default until the user changes it. Which means: change a default in your templates, and every entry the user never touched picks it up. An item may be listed more than once, for two rows of one preset; each gets its own entry and id.

---

## Pointing inputs at a mapping

Every builder input file names its mapping at the top:

```json
{ "mapping": "widgets", "configs": { "..." } }
```

Spread one mapping's inputs across as many files as you like — they all share the same loop values.

`"mapping": "none"` means no loop values: one pass, for templates that only need an `index`, `range` or `items` loop. Any name that isn't a defined mapping behaves the same way, silently, so check the spelling. A JSON input file with no `"mapping"` key is skipped entirely. An includes XML file with no `<mapping>` element uses `none`.

**Token fallback across entries.** When a label, description, or onclick token isn't on the highlighted entry, it falls back to the first *other* entry in the same mapping that has it (the highlighted entry always wins on collision). Handy for mappings where each entry carries different fields — a button on one row can read a flag stored on another. Editor-side only: build templates never fall back across entries, so a `{token}` in an includes or variables template still needs to exist on the entry being expanded.

---

## `music_genres` — the helper's genre buckets

A static mapping the addon builds from `resources/lib/shared/genres.py`, the same table the [daily mixes](../plugins/library.md#daily_mixes) group their cards by. Its items are the terms a genre icon tests, in the order to test them, each `{genre_keyword}`; its `metadata` gives each term's `genre_bucket`, a bucket name (`HipHop`, `PostRock` …) or `none` for a genre that should show the skin's fallback, and its `genre_match`, how to test it. Kodi takes the first row that matches, so the order does the work:

1. exceptions (`contains`, found anywhere in `ListItem.Genre`): genres a later, shorter term would file wrongly (`dancehall` before `dance`, `wassoulou` before `soul`);
2. each bucket's keywords (`contains`), narrow buckets before the broad ones they split from (Blues before Rock, Techno before Electronic);
3. MusicBrainz genres no term finds (`contains` from seven letters; `tag`, a whole tag only, for shorter ones, so `oi` is not found in "Choir"), by the bucket of the genre MusicBrainz lists them as a subgenre of (`phonk` under Hip Hop). From a snapshot `tests/genre_snapshot.py` refreshes by hand; `tests/genre_offline.py` checks every MusicBrainz genre still gets its bucket.

A template block gives a skin its icon cascade. A `tag` row tests the whole tag between Kodi's default music `itemseparator`, ` / ` (a skin whose users change it gets these rows only for an item with one genre); its `String.Contains` is false for nearly every row. Kodi doesn't keep the written order of an AND, though: it moves a later test that made it false to the front, so once a genre has contained a term but not as a whole tag, that row runs its four tag tests first:

```json
"values": [
  [
    { "filter": "equals({genre_match}, contains) + not equals({genre_bucket}, none)", "condition": "String.Contains(ListItem.Genre,{genre_keyword})", "value": "icons/genres/{genre_bucket}.png" },
    { "filter": "equals({genre_bucket}, none)", "condition": "String.Contains(ListItem.Genre,{genre_keyword})", "value": "icons/MusicNote.png" },
    { "filter": "equals({genre_match}, tag)", "condition": "String.Contains(ListItem.Genre,{genre_keyword}) + [String.IsEqual(ListItem.Genre,{genre_keyword}) | String.StartsWith(ListItem.Genre,{genre_keyword} /) | String.EndsWith(ListItem.Genre,/ {genre_keyword}) | String.Contains(ListItem.Genre,/ {genre_keyword} /)]", "value": "icons/genres/{genre_bucket}.png" }
  ],
  { "value": "icons/MusicNote.png" }
]
```

Kodi trims a param's outer spaces (`CUtil::SplitParams`), hence `phonk /` for `"phonk / "`. A template that borrows the list with `items_from` reads a term's fields as `{@music_genres:{genre_keyword}.genre_bucket}`. A daily mix card needs none of this: it names its bucket in `ListItem.Property(mix_bucket)` ([daily_mixes](../plugins/library.md#daily_mixes)). Bucket names are generic and the icons are the skin's: a skin ships an image per bucket it shows, or its own `music_genres`.

---

## Next

- [Variables](03-variables.md) — mappings in action with the simplest builder
