# Folder Trail

The path above the folder a file listing shows, for a bar or heading that shouldn't
repeat the folder's own name (`Container.FolderName`). Kodi has no label for it: it
gives the current folder's name and its raw path only. The trail starts at the source
holding the folder, by the name the user gave it, then each folder between the source
and the folder's parent. At a source's top it is empty (the level above is the source
list, which the skin names). With sources inside sources, the innermost one counts.

```xml
<content>plugin://script.copacetic.helper/?info=folder_trail&amp;media=pictures&amp;path=$INFO[Container.FolderPath]</content>
```

The URL changes only when the folder does, so Kodi calls it once per folder, never
while scrolling. Pass the path with `$INFO`, not URL-encoded, as
[`clean_name`](clean_name.md)'s: the item echoes it as Kodi gave it, so a skin can
compare it with `Container.FolderPath` and hide the label until the answer for the
folder on screen is in.

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `media` | `video`, `music`, `pictures`, `files` | required | Whose sources to look in (`Files.GetSources`) |
| `path` | a folder's path | required | The folder |
| `separator` | any text, URL-encoded | ` › ` | Joins the names in the label |

It returns one item: its label is the trail, and its `path` property the path echoed.

- A multipath source works: in a subfolder its sources share, the first one's path
  stands for it.
- A network source's user name and password don't get in the way.
- A folder outside every source (opened from a favourite or Files) gives its parent
  folder's name alone.
- A plugin's, a UPnP server's, a web server's or an archive's folder gives none, in a
  source or not: their paths aren't folder names.
- Folder names are decoded as Kodi decodes a folder's own label (`%20` and `+` are
  spaces), so the trail matches what the breadcrumb showed on the way down.
