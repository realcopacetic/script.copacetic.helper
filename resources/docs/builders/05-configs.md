# Configs Builder

A config decides which values a setting is allowed to have: a master list, rules that trim it, and a default. Configs are not written to any XML file. The editor reads them when a settings window opens, and the builders read them at build time to fill in the default of every setting the user hasn't changed.

The classic case: an "art" setting offering fanart, poster, and square — except albums only look right in square, so the other two are removed for albums.

---

## Input

JSON files in `extras/templates/configs/`. The file's `mapping` must be the mapping whose [`config_fields`](02-mappings.md#config_fields--the-settings-each-entry-has) name these configs:

```json
{
  "mapping": "content_types",
  "configs": {
    "{content_type}_art": {
      "items": {
        "fanart": "$LOCALIZE[31007]",
        "poster": "$LOCALIZE[31006]",
        "square": "$LOCALIZE[31008]"
      },
      "filter_mode": "exclude",
      "rules": [
        {
          "condition": "In({content_type}, [addons, favourites, albums, songs, images])",
          "value": ["fanart", "poster"]
        }
      ],
      "default_key": "window",
      "defaults": { "videos": "fanart", "*": "square" }
    }
  }
}
```

| Field | Default | What it does |
|---|---|---|
| `items` | `[]` | The master list — plain list, or object of value → display label |
| `filter_mode` | `"exclude"` | `"exclude"` removes what rules match; `"include"` keeps only what rules match |
| `rules` | `[]` | Conditions plus the values they match |
| `default_key` | the mapping's `key` placeholder | Which token picks the row in `defaults` |
| `defaults` | — | Default per group, `"*"` as wildcard. Without it, the first surviving value is the default. |
| `dependent_fields` | `[]` | Other settings this config's rules read — see below |
| `separator` | — | Lets a stored value be several items joined by it (`eng\|jpn`), as a `multiselect` button writes ([Onclick](06-controls.md#onclick)); without it only one item stands. Use `\|`: a comma would split a `RunScript` parameter. |
| `templates_from` | the file's `mapping` | Mappings this config serves — see [One definition, several mappings](#one-definition-several-mappings) |
| `preset_fields` | `[]` | Sibling settings whose defaults this setting's value picks — see [Presets and Custom](#presets-and-custom) |
| `custom_label` | — | What this setting's control shows once one of its `preset_fields` is overridden |

Each rule is `{"condition": "...", "value": [...]}`. `condition` is required; `value` defaults to an empty list.

---

## Values vs labels

**Plain list** when the value is fine to show as-is:

```json
"items": ["thumbnail", "fullscreen"]
```

**Object** when the stored value and the shown label differ. Keys are stored and matched; values are what the user sees:

```json
"items": { "true": "$LOCALIZE[186]", "false": "$LOCALIZE[106]" }
```

Every boolean toggle uses this so users see "Enabled / Disabled". Rules and defaults always use the **keys**, never the labels.

---

## Rules

Each rule: a `condition` ([Rule Engine](08-rule-engine.md), tokens filled in first) plus the `value` items it matches. All rules run; the matches pool together; then:

- **exclude** — keep everything NOT matched ("start full, remove what doesn't apply")
- **include** — keep only what matched ("start empty, add what does"). The surviving values come out in *rule* order, not `items` order, and without `defaults` the first one is the default. So a trailing `"condition": "true"` rule works as an "otherwise" branch.

For the art config above: albums match the rule, so fanart and poster go — only square is left. Movies match nothing — all three stay.

> [!IMPORTANT]
> `items` is the whole universe. A rule value that isn't in `items` does nothing, silently. A default that isn't in `items`, or was filtered out, falls back to the first surviving value. If `exclude` mode removes everything, the setting has no values and no default: it is left out of the entry and a warning is logged. If `include` mode matches nothing for an item, that is an error and the build stops — add a `"condition": "true"` catch-all rule.

---

## Defaults

`default_key` picks which token looks up the row in `defaults`:

```json
"default_key": "window",
"defaults": { "videos": "fanart", "*": "square" }
```

Videos-window content types default to fanart; everything else to square. If rules removed the default, the first surviving value is used instead. If only one value survives, it's the default *and* the only option — the editor disables the control.

---

## One config per item, or one shared

A config name containing the mapping's token — `{widget_preset}_layout` — resolves separately for each item, so each preset can filter differently and its rules can use `{widget_preset}`.

A plain name — `sortorder` — is one definition shared by every item that points at it. It is still resolved for each entry, against that entry's values, so its rules can use the loop token and its `defaults` can be keyed by item like any other.

**Overriding one item.** The config name in `config_fields` is filled in first, and a config with that exact name wins. With `"art": "{content_type}_art"`, a config named `albums_art` is used for albums and `{content_type}_art` for everyone else.

### One definition, several mappings

`templates_from` files one config under each mapping it lists, in place of the file's own `mapping` (a name or a list; list the file's mapping too if it should keep the config). Each listed mapping looks the config up by the same name, so it suits plain names (`grid_top`), not names built from one mapping's token (`{widget_preset}_rows`). Its rules and defaults resolve against each mapping's entries as usual:

```json
"marquee_top": {
  "templates_from": [ "widgets", "search" ],
  "dependent_fields": [ "rows" ],
  "items": [ "780", "680", "580" ],
  ...
}
```

In Copacetic, `configs_widgets.json` serves Search's rail geometry (`grid_*`, `marquee_*`), `texture_item`, `vue_art` and `widget` this way, and `sortorder` to the widget group tabs. The same key works on [controls](06-controls.md#input) and, at build time, on [variables](03-variables.md#templates_from--one-template-several-mappings), expressions and includes. If two files give one mapping a config or control of the same name, the file whose name sorts last wins, even when the other is the mapping's own file.

---

## Rules that read another setting

Allowed values can depend on a *different setting's* current value, not just which item this is. Widget `art` depends on `layout` — a reel only takes fanart:

```json
"{widget_preset}_art": {
  "dependent_fields": ["layout"],
  "items": { "fanart": "...", "poster": "...", "square": "..." },
  "rules": [
    { "condition": "equals({layout}, reel)", "value": ["fanart"] },
    { "condition": "equals({layout}, showcase)", "value": ["fanart", "poster"] }
  ]
}
```

`dependent_fields` makes `layout` resolve first, so `{layout}` in the rules is always a real value. When the user changes the layout, the art options refilter on the spot, and a now-invalid stored value snaps to the default.

> [!WARNING]
> If a rule reads another setting's token (`{layout}`, `{art}`, `{autoplay}`, …), list that setting in `dependent_fields`. Otherwise the config can resolve before the other setting exists, and the build stops with an unknown-token error instead of waiting. An unknown token in a rule condition always stops the build.

A rule can read a setting of another mapping with a reach to its row,
`{@mapping:item.field}` ([Overview → Placeholders](01-overview.md#placeholders)). Copacetic
locks Reel to Zoom with Effects' *Slide in Reel* part, on the copacetic mapping's `home` row:

```json
"{widget_preset}_transition": {
  "items": { "reel": "...", "zoom": "..." },
  "rules": [ { "condition": "equals({@copacetic:home.effects_reel_slide}, false)", "value": ["reel"] } ]
}
```

No `dependent_fields` entry is needed (the other mapping's row resolves on its own), and a
stored `reel` gives way to the default while the part is off, and comes back with it. A
reach that leads back to the row being resolved (its own mapping's row, or two mappings
reaching each other) stops the build with an error naming it.

---

## Presets and Custom

One setting can stand for a set of others: a level that picks several switches at once,
each still open to change. The sibling configs take their defaults from the level with
`default_key` and `dependent_fields`, and the level's own config names them in
`preset_fields`:

```json
"effects": {
  "items": { "full": "Full", "light": "Light" },
  "defaults": { "*": "full" },
  "preset_fields": [ "effects_typing" ],
  "custom_label": "Custom"
},
"effects_typing": {
  "items": [ "true", "false" ],
  "dependent_fields": [ "effects" ],
  "default_key": "effects",
  "defaults": { "light": "false", "*": "true" }
}
```

- An unset `effects_typing` follows the level: `true` at Full, `false` at Light.
- Writing a value that differs from the level's stores it as an override, and the
  level's control shows `custom_label` instead of the level's label while any override
  is stored. Writing the level's own value back removes the override.
- Writing the level, from its control or `set_runtime_field`, removes every override,
  so all of `preset_fields` follow the new level again.
- A cycle on the level, pressed while it shows `custom_label`, first writes the level
  it already holds, so the overrides go; the next press moves on.
- An editor's scoped Reset (`controls` or `item`) keeps the level and removes the
  overrides.

Each field must be in the same entry as the level (one item's `config_fields`), as
defaults read only their own entry.

---

## Next

- [Controls](06-controls.md) — the UI that presents these options
