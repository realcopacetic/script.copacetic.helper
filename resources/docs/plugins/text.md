# Text Image Helper

Draws a piece of text into a PNG image and returns its path. The image is white text
on a transparent background, so you colour it with `<colordiffuse>`. Use it when a
label needs something Kodi's own labels cannot do, such as custom letter spacing or
line height.

Images are cached by their content. The same text and settings return the same file
straight away.

Sizes are in skin pixels (1920×1080), but the image is drawn at the GUI's resolution:
twice the box on a 4K GUI, so it shows 1:1 there, as Kodi's own labels do. Give the
image control the box's width (or `aspectratio keep`), not the image's own size.

## Plugin path

```xml
<control type="list" id="9360"><!-- hidden helper container; id is an example -->
  <itemlayout />
  <focusedlayout />
  <content>plugin://script.copacetic.helper/?info=text&amp;target=50&amp;focus_guard=$INFO[Container(50).CurrentItem]&amp;text=$INFO[Container(50).ListItem.Plot]&amp;text_font=special://skin/fonts/MyFont-SemiBold.ttf&amp;text_size=46&amp;text_line_height=1.1&amp;text_letter_spacing=-1.5&amp;text_width=1280&amp;text_height=660</content>
</control>

<control type="image">
  <width>1280</width>
  <height>660</height>
  <aspectratio aligny="top">keep</aspectratio>
  <texture>$INFO[Container(9360).ListItem.Art(text)]</texture>
  <colordiffuse>FFFFFFFF</colordiffuse>
</control>
```

**Served.** In an info dialog (Copacetic's `9360` with probe `6936`, see
[served lists](../service/serve.md)), the probe holds these params without the
`plugin://…?` prefix.

## Parameters

| Param | Accepted values | Default | What it does |
|---|---|---|---|
| `text` | any text | — | The text to draw. Kodi's formatting tags (`[B]`, `[COLOR …]` and the rest) are dropped. A `[CR]` or a newline starts a new line, as Kodi draws it, so `[CR][CR]` leaves a blank line between paragraphs; `[TABS]` is a space. When the text doesn't fit, the paragraph that overflows ends at its last full sentence. With no full sentence, the text ends with the paragraph before it, or an ellipsis if it is the first paragraph. Nothing is returned when empty. |
| `text_font` | a font name from the skin's `Font.xml`, or a font file path (`special://` or absolute) | — | The font to draw with. A `Font.xml` name takes its file from the fontset the user has picked (Settings › Interface › Skin › Fonts), so a Chinese fontset's font draws Chinese text; `text_size` still sets the size. If Kodi can't find that font's file, the text is drawn in `arial.ttf`, as Kodi does. A value ending in `.ttf` or `.otf` is read as a font file. |
| `text_size` | whole number (pixels) | `42` | Font size. |
| `text_width` | whole number (pixels) | `1280` | Wrap width, and the width of the image in skin pixels. Lines break where Kodi breaks them: at plain spaces (a no-break space holds), with a word wider than this cut after the last letter that fits. |
| `text_height` | whole number (pixels) | `720` | Most height allowed. Text that does not fit is cut at a whole line, as `text` describes. |
| `text_headings` | a `Font.xml` name | — | Draw headings in this font and size: the first line, and each line that follows a blank one. Each is kept to one line, ending in an ellipsis if it is too long, on the text's line spacing, and a heading larger than the text makes the image taller by the difference on top. When the text is cut and nothing after a heading fits, the heading goes too. The size is the font's own in `Font.xml`: `text_size` doesn't change it. A name that isn't in `Font.xml` logs a warning and draws no headings. |
| `text_line_height` | decimal | `1.3` | Line spacing, as a multiple of the font size. |
| `text_letter_spacing` | decimal | `0.0` | Extra space between letters, as a percentage of the font size. Negative values pull letters closer. |
| `target_id` | control id | — | A control to size to the text: its height is set to the image's before the item returns. The control is looked up in the window the call started in: its info dialog with `dialog=true` or `target=item` (see [Plugin Helpers](plugin_helpers.md#the-focus-guard)), else the current window. A dialog opened on top since then does not change this. If that window has been replaced, or the control is not in it, nothing is returned. |
| `target` | container id, or `item` | — | Container used by the focus guard. `item` reads the window's own item, as in an info dialog. |
| `focus_guard`, `focus_ids`, `identity_labels`, `identity_container`, `dialog` | | | Focus guard. `dialog=true` also picks the window for `target_id`. See [Plugin Helpers](plugin_helpers.md#3-guarding-against-fast-scrolls-and-container-moves). |

## What you get back

| Infolabel | Value |
|---|---|
| `ListItem.Art(text)` | Path to the PNG image. |
| `ListItem.Property(text_height)` | Height of the image in skin pixels (only as tall as the lines drawn). |

To size a control to the text, pass its id as `target_id`: the height is set before
the item lands, so a condition on `ListItem.Art(text)` never sees the old size. To
size it from somewhere else, the [reposition](reposition.md) helper can read
`text_height`:

```xml
<content>plugin://script.copacetic.helper/?info=reposition&amp;target_id=4360&amp;w=1280&amp;h=$INFO[Container(9360).ListItem.Property(text_height)]</content>
```
