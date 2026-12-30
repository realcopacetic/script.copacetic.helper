# Clean Name

Turns a file name such as `Batman.Begins.2005.1080p.BluRay.x264.mkv` into something
readable, with Kodi's own clean-up (`xbmc.getCleanMovieTitle`, which follows the user's
`cleanstrings` in `advancedsettings.xml`). Use it for files outside the library, whose
labels are their file names. The name is read from the path as Kodi reads it: a web or
DAV path's `?` options and URL-encoding don't get in the way, and a `stack://` path
gives the stack's name (Kodi's own stacking rules).

Pass the path with `$INFO`, not URL-encoded: Kodi hands the plugin URL's values over
raw and the helper reads `path` and `label` as they come. One limit: a `|` in the path
(a file name with one, or `|User-Agent=…` options) ends the plugin query there, so
`label` is lost and a skin matching on it shows nothing.

```xml
<content>plugin://script.copacetic.helper/?info=clean_name&amp;path=$INFO[ListItem.FileNameAndPath]&amp;label=$INFO[ListItem.Label]</content>
```

Served, it is a row of a details list's probe ([served lists](../service/serve.md)): the same
params without the `plugin://…?` prefix. The probe is read whole, so a `|` there cuts
nothing.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `path` | a file's path | required without `near` | The file to name |
| `label` | any text | empty | Echoed as the item's label, so you can check it still matches the focused item |
| `near` | offsets from the focused item, comma-separated, as `-1,1` | none | Names those files too, read as `ListItem(-1)`, `ListItem(1)` … of the focused container, so their titles are ready as focus moves to them. With `near`, `path` may be empty (a `..` row has none) |

It returns one item, with these properties (each only when found):

| Property | Value |
|---|---|
| `clean_title` | A film's title, or an episode's title |
| `clean_year` | A film's year |
| `clean_tvshowtitle` | For a file named like an episode (`S01E07` or `1x07`): the show |
| `clean_episode` | The episode's code, as `1x07` |
| `clean_name` | One line for a title: `1x07 • Title`, `Show • 1x07` without an episode title, else the film's title |
| `near_path_N`, `near_name_N` | The path and `clean_name` of the file at `near`'s Nth offset, N from 1; neither for a library item, a path that isn't valid UTF-8, or a name that comes out empty |

A name written wholly in small letters has each word's first letter raised
(`stath.lets.flats` gives `Stath Lets Flats`); one with any capital is left as written.

A byte in the name that isn't valid UTF-8 becomes `?`. Kodi decodes a literal escape
in a local or network file's name to a raw byte, so `Am%E9lie.2001.mkv` gives
`clean_title` `Am?lie` and `clean_year` `2001`.

A stack of episode parts whose name Kodi cuts at a year (`Show.2005.S01E07.part1.mkv`)
gives the show and the code, but no `clean_title`: the parts' titles end in their
part number.

## Every name of a list

`info=clean_names` names every item of a list on screen, for rows drawn outside it. It
only works as a [served list](../service/serve.md), into a `fixedlist` of its own:

```xml
<label>info=clean_names&amp;cursor_of=50&amp;folder=$INFO[Container.FolderPath]&amp;count=$INFO[Container.NumAllItems]</label>
```

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `cursor_of` | a list's id | required | The list whose items it names, and whose place it follows |

Other params, such as `folder` and `count` above, are not read. They are there so the
probe's text changes when the listing does.

Each item's label is that item's title, else its clean name, else its label, and `ListItem.Property(path)` its path (any part
that isn't valid UTF-8 left out). They are in the list's order, with a `..` row's (or a
blank) last, as Kodi counts that row as place 0. If the listing changes while it is
read, nothing is returned.

A list served with `cursor_of` stays bound while its probe's text does, so put what
changes the listing in the probe (its folder, count and sort). Each ring moves it to the
named list's place; to keep up between rings, move it from the row's own focus button:

```xml
<onfocus>Control.Move(9070,$INFO[Container(9070).CurrentItem,-])</onfocus>
<onfocus>Control.Move(9070,$INFO[Container(50).CurrentItem])</onfocus>
```

Those land one frame after the listing's own move.

Kodi keeps every label it has been asked for until it restarts, three an item here, and
each one slows later window loads a little. So leave the probe empty for a very long list
(Copacetic 2 stops at 300).

The playing file gets the same names as `player_clean_*` properties, from the service
(see [Player properties](../service/player.md#identity-and-clean-names)).
