# Overview

The builder system writes the repetitive parts of your skin for you: variables, expressions, and include calls. It also powers the settings windows (the Dynamic Editor) where users configure views, widgets, and menus.

The pieces:

- **Mappings** — the lists you loop over, and what each item knows about itself.
- **Configs and controls** — the settings UI: what options exist, what the user can change.
- **Variables, expressions, includes** — templates that turn into skin XML.
- **The settings file** (`runtime_state_<skin id>.json`) — where every user choice is stored. The editor writes it; the builders read it.

---

## One value, start to finish

How a widget's `layout` setting travels through the system:

**1. The mapping** says widgets have a `layout` field, and names the config that governs it:

```json
"config_fields": { "global": { "layout": "{widget_preset}_layout" } }
```

**2. The config** says which layouts each preset allows:

```json
"{widget_preset}_layout": {
  "items": { "strip": "Strip", "grid": "Grid", "showcase": "Showcase" },
  "defaults": { "*": "strip" }
}
```

**3. The control** gives the user a slider for it:

```json
"widget_layout": { "field": "layout", "id": 202, "control_type": "sliderex", "label": "Layout" }
```

**4. The settings file** stores the choice:

```json
{ "runtime_id": "f6698793-...", "mapping_item": "next_up", "layout": "strip" }
```

**5. The includes template** puts it in your skin:

```xml
<include content="ctn_{layout}">  →  <include content="ctn_strip">
```

---

## Where the files live

Everything the builder reads lives in your skin, under `extras/templates/`:

| Folder | Holds | Format |
|---|---|---|
| `mappings/` | The lists you loop over | JSON |
| `configs/` | Allowed values and defaults for each setting | JSON |
| `controls/` | The settings window controls | JSON |
| `variables/` | Variable templates | JSON |
| `expressions/` | Expression templates | JSON |
| `includes/` | Include templates | XML |

Every `*.json` (or `*.xml` for includes) file directly inside a folder is read, in file-name order. Sub-folders are not read. Having at least one of these folders is how a skin opts in: the service only runs the builder, and everything else it does (see [Background Service](../service/index.md#opting-in)), for a skin that has one. The helper's context menu items also show only in such a skin.

The builder writes three files into your skin's `16x9/` folder. A file whose template folder is missing or empty is still written, with nothing in it, so all three always exist:

| File | Use with |
|---|---|
| `script-copacetic-helper_variables.xml` | `$VAR[name]` |
| `script-copacetic-helper_expressions.xml` | `$EXP[name]` |
| `script-copacetic-helper_includes.xml` | `<include>name</include>` |

Include each one once from your skin. The addon also keeps three files per skin in its own profile folder (`special://profile/addon_data/script.copacetic.helper/`), named after your skin's add-on id: `runtime_state_<skin id>.json` (the settings file), `resolver_cache_<skin id>.json` (a copy of your mappings, configs and controls that the settings windows read) and `build_pieces_<skin id>.json` (the last build's output, kept by template group). A folder `outputs_<skin id>/` there holds that profile's own copy of the output files, which [`load_profile`](../script/actions.md#load_profile) puts back on a switch. After a reset, `before_reset_<skin id>.json` holds the settings file as it was, for an undo.

---

## When things build

| When | What runs |
|---|---|
| Kodi starts, or the user switches to your skin (production) | The settings file gains entries for any `dynamic` mapping it doesn't have yet. If that happened, or the resolver cache is missing or was built for another skin, another version of the skin or helper, or template files since changed (a file's size or time), or the settings file changed since that build (Kodi was killed before a settings window's close could build), or an output file isn't the one that build wrote (another Kodi profile wrote it: profiles share your skin's folder but keep their own settings file and cache), everything is rebuilt. A switch through the [`load_profile`](../script/actions.md#load_profile) action first puts back the new profile's own last outputs, when they were built for this skin, helper and templates, so it needs no rebuild. Otherwise only output files that are missing are built. A file is written only when its content changed, and `ReloadSkin()` follows only if one was. |
| The skin is updated in place (same folder, new version) | The same check as at start-up. |
| An output file is replaced or removed while your skin is active, for example by installing a zip of the same version | The same check as at start-up, a few seconds later, once the files stop changing. Files the last build wrote (as the resolver cache records them) are left alone; a missing file always runs the check. |
| Kodi starts, the user switches to your skin, or it is updated in place (dev mode) | Everything is rebuilt, then `ReloadSkin()` |
| User closes a settings window with changes | Everything is rebuilt; `ReloadSkin()` follows only if an output file changed. See [On close](09-runtime-state.md#on-close). |
| `action=rebuild` | Everything is rebuilt, then `ReloadSkin()` |
| A settings window opens | Configs and controls are read from the resolver cache, which every successful build refreshes. A build drops the cache first, so a failed one leaves none and the next start rebuilds everything. If the cache is missing or was built for another skin, another version of the skin or helper, or template files since changed, they are read from your template files instead. Nothing is built. |

"Everything" means all three output files and the resolver cache. The start-up check runs each time your skin becomes active.

A build of all three files reuses the last one's output for each group of templates (one file's templates for one mapping) whose inputs are unchanged: the group's own templates, its mapping and every mapping it looks up (`items_from`, `{@mapping:item.field}`) read the same, and for a `dynamic` mapping its entries read the same (stored values and config defaults alike) in the fields the group's templates, or its mapping's `metadata` or `tokens`, name. A setting no template names, one only your skin reads, rebuilds no group. It must also be the same skin, and the content of the helper's build code (`resources/lib/builders/` and the shared modules it imports) unchanged. A new skin or helper version, or a template file that was saved again with the same content, changes nothing by itself. So a skin update rebuilds only the groups it edited, a helper update that leaves the build code alone rebuilds none, closing a settings window rebuilds only the mappings it changed, and a file whose groups all come out as before isn't written out again. A group whose `filter` or rule asked Kodi (`xml()`, `focused()`) is built every time, and `action=rebuild` reuses nothing.

### Shipping the first build

A new user, and every new Kodi profile, has no last build, and one the helper's older build code made can't be reused, so the next one makes every group. A skin can ship that build:

1. From a checkout of the helper version your skin requires, run `python3 tests/build_offline.py <skin> <out> --pieces <file>` (the script isn't in the installed addon).
2. Copy the three files in `<out>/16x9/` into your skin's `16x9/`, and `<file>` to `extras/factory/build_pieces.json`.
3. Make them again for each release, just before zipping.

A profile whose `build_pieces_<skin id>.json` is missing, or was made by other build code, then starts from yours, at the start-up check outside dev mode. The rules above still apply: a group whose templates, mappings or entries differ from your build's is built again, as is one that asked Kodi. A missing file, or one made by other build code or for another skin id, is ignored and everything is built.

If a build fails, no `ReloadSkin()` follows and a notification appears. See [Troubleshooting](11-troubleshooting.md#a-notification-says-the-skin-build-failed).

---

## Working on your skin

**Production (default):** the service only builds what is missing, as above. Fast starts for users: the skin reloads only on a start that changed an output file. The output files are generated, not for editing: a hand edit lasts until the next check (a start, a switch to your skin or an update) or rebuild.

**Dev mode** (Addon Settings → Developers): rebuild everything each time your skin becomes active (Kodi start, switching to it, or an in-place update), then reload the skin.

**Reset and rebuild** (a button under dev mode, the `rebuild` action with `reset=true`): asks first, then sets the active skin's settings file aside, deletes its resolver cache, rebuilds from defaults and reloads the skin. If the build fails, the settings file and outputs go back as they were. **Undo last reset** (`undo=true`) brings the settings file back; only the last reset's is kept. You need a reset only when the *list of entries* should change: a new `items` or `default_order` on an existing dynamic mapping, or a changed `parent` in metadata. Other metadata and `config_fields` are read live, so a rebuild picks them up. A brand-new dynamic mapping gets its entries on the next start without a reset.

**Rebuild from anywhere:**

| Script | Effect |
|---|---|
| `RunScript(script.copacetic.helper,action=rebuild)` | Rebuild everything, keep user settings, reload |
| `RunScript(script.copacetic.helper,action=rebuild,reset=true)` | Ask, set the settings file aside, delete the resolver cache, rebuild from defaults, reload |
| `RunScript(script.copacetic.helper,action=rebuild,undo=true)` | Bring back the settings file from before the last reset, rebuild, reload |

---

## Placeholders

Templates use `{curly_brace}` tokens. The builder fills them in, once per loop pass. Available:

- The mapping's declared names — `{content_type}`, `{widget_preset}`, …
- Everything in the current item's `metadata` — `{label}`, `{window}`, …
- Everything on the entry, when the mapping is `dynamic` — stored values, config defaults for unset fields, and `{runtime_id}` / `{parent}`
- `{index}` — on a `dynamic` mapping always (counting from 1, or from the template's `index` start); on a static mapping only when the template declares `index`
- `{range}` when the template declares `range`, `{item}` when it declares `items`, and the borrowed mapping's own names when it declares `items_from`
- `{count}`, `{is_first}`, `{is_last}` — total loop size and position after filtering, as strings (`"true"`/`"false"` for the last two) you can drop straight into Kodi conditions
- `{instance}` — how many earlier passes, after filtering, share this pass's mapping item: `0` for the first widget of a preset, `1` for the second, and so on
- `{parent_instance}` — the same count among passes that share this pass's `{parent}`: `0` for a parent entry's first child, `1` for its second, and so on. Passes with no parent count together.
- Simple maths on whole numbers: `{index+2002}`, `{index*10}`, `{min(count*100, 800)}`. Operators: `+ - * / // %`, brackets and a leading minus; functions: `min`, `max`, `ceil`, `sqrt`. Every name in the sum must hold a whole number.
- The mapping's `tokens` — see [Mappings → tokens](02-mappings.md#tokens--shared-snippets-for-borrowing-templates)
- `{@mapping:item.field}` — reach into *any* mapping's metadata directly, no loop required: `{@windows:{window}.window_is}` reads the `window_is` field from the windows item named by `{window}` (inner tokens fill first). The field must be a string. For a dynamic mapping the item's runtime row comes first, its stored or default value: `{@copacetic:home.effects_background}` is the Background the user picked. A template group that reads a row this way is rebuilt when that mapping's rows change.

Tokens can nest: inner braces fill first. There is no escape for a literal `{`: any `{…}` in a template is read as a token. That goes for template text only: a value filled in is pasted as it is and never read for tokens again, so an entry whose browsed `content` is `plugin://…/?q={"a":1}` builds as written, in a `filter` too.

**When a token can't be filled in**, the build stops with an error naming the token, the template and the mapping, wherever the token is: template names, `filter`, a mapping's `tokens`, variable rows, expression rules and include bodies alike. A misspelt token never quietly builds as empty text. A token that some items legitimately lack is marked optional with a trailing `?`: `{xsp?}` is the item's `xsp` where it has one and an empty string where it doesn't (and an include param or attribute that ends up empty is dropped). `{@mapping:item.field}` reaches can't be optional: an unknown mapping, item or field, or a non-string field, always stops the build.

**Who wins when names collide.** Each pass builds one dictionary of values, and lookups go: the pass's own values first — loop names, item metadata, entry fields (dynamic mode) — then the mapping's `tokens` underneath. A token never overrides something the pass already knows. Tokens are themselves rendered against the pass before they're added, so they can contain placeholders and `{@…}` reaches (`"slot_range": "{@views:{layout}.slot_range}"` on Copacetic's widgets mapping fills from each entry's `layout`). `{@…}` values, by contrast, are looked up and pasted literally — anything inside them is *not* rendered again, so `"range": "{slot_range}"` on a borrowed item stays as those twelve characters. Rule of thumb: caller-dependent placeholders go in the caller's tokens, never in the borrowed field. And a token can stand in for a placeholder the template expects but the pass doesn't supply — see [Mappings → tokens](02-mappings.md#tokens--shared-snippets-for-borrowing-templates).

---

## The three kinds of mapping

A mapping's `mode` plus one control decide everything about how it behaves:

| Mapping `mode` | Has an Add control? | What you get |
|---|---|---|
| `static` | — | Loop values for building only. Nothing stored, no settings window. (Example: `windows`.) |
| `dynamic` | No | A **fixed list**: entries created automatically, user edits each entry's settings but can't add or remove. (Example: view settings.) |
| `dynamic` | Yes | An **editable list**: user adds, deletes, and reorders entries. (Example: widgets, menus.) |

"An Add control" means one control in the window carries `role: "item_picker"` or `role: "add_action"` — see [Controls](06-controls.md#the-add-control-item_picker-and-add_action). Its presence is the only thing that separates a fixed list from an editable one.

Put simply: anything that gets a settings window must be `dynamic`. `static` mappings exist only as loop fuel for the builders.

Two useful details:

- **Nothing is stored as a Kodi skin string.** Every user choice is a field on an entry in the settings file. When skin XML outside the editor needs to read one, declare a [skin mirror](02-mappings.md#skin_mirrors--let-skin-xml-read-a-runtime-value) — the skin setting is a one-way projection; the entry stays the source of truth.
- **Automatic entries get the same ids every time.** Reset the list and the ids come back identical, so anything referencing them (parent links, baked XML) keeps working. Entries the *user* adds get random ids.

The payoff over old-style pre-allocated skin strings: an editable list has no size limit. You define a "custom" widget once; the user makes as many as they like.

---

## The docs

- [Quickstart](00-quickstart.md) — one feature, end to end. Start here.
- [Mappings](02-mappings.md) — the lists behind everything
- [Variables](03-variables.md) — the simplest builder
- [Expressions](04-expressions.md) — combined boolean conditions
- [Configs](05-configs.md) — allowed values and defaults
- [Controls](06-controls.md) — the settings UI
- [Includes](07-includes.md) — filling your own includes with data
- [Rule Engine](08-rule-engine.md) — the condition language
- [Runtime State & Dynamic Editor](09-runtime-state.md) — the settings file and windows
- [Use cases](10-use-cases.md) — three worked examples
- [Troubleshooting](11-troubleshooting.md) — symptom → cause → fix
