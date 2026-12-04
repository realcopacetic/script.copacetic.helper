# Comments removed or rewritten: `resources/lib/art/policy.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L82:
  ```
  # per art and label: a rewrite evicts its own
  ```
  → rewritten: Keyed per art and label, so a rewrite evicts only its own.

## resolve_art_type

- L162:
  ```
  # Episode-friendly heuristic: prefer thumb if fanart mirrors tvshow.fanart
  ```
  → rewritten: For episodes: prefer the thumb when the fanart only mirrors tvshow.fanart.
- L170:
  ```
  # Return first valid path from priority list (or from art_type itself)
  ```
  → removed

## ColorConfig

- L179:
  ```
  # --- Sizing & Scaling ---
  ```
  → removed
- L180:
  ```
  # Default fallback UI coordinate size
  ```
  → rewritten: The skin's coordinate frame when none is given.
- L181:
  ```
  # Downsample bounds for cropping
  ```
  → rewritten: Downsample bounds before cropping and before blurring.
- L182:
  ```
  # Downsample bounds before blurring
  ```
  → removed
- L184:
  ```
  # --- Image Processing ---
  ```
  → removed
- L185:
  ```
  # Default Gaussian blur radius in pixels
  ```
  → rewritten: Gaussian blur radius, px.
- L186:
  ```
  # Transparent art is composited on this (skin squidink)
  ```
  → rewritten: Transparent art is composited on this (the skin's squidink).
- L187:
  ```
  # JPEG export quality (1-95)
  ```
  → rewritten: Pillow's JPEG quality, 1-95.
- L188:
  ```
  # Enable JPEG optimization (slower save, smaller file)
  ```
  → removed
- L189:
  ```
  # Enable progressive JPEG encoding
  ```
  → removed
- L190:
  ```
  # Chroma subsampling ("4:4:4" for max detail)
  ```
  → removed
- L191:
  ```
  # Enable PNG optimization
  ```
  → removed
- L192:
  ```
  # PNG zlib compression (0 fastest, 9 smallest)
  ```
  → rewritten: 0 is fastest, 9 smallest.
- L194:
  ```
  # --- Sampling & Extraction ---
  ```
  → removed
- L195:
  ```
  # Colors in the adaptive palette (lower is faster)
  ```
  → removed
- L196:
  ```
  # Downsampled square size for palette extraction
  ```
  → rewritten: Square sizes art is downsampled to for the palette and for luminance sampling.
- L197:
  ```
  # Downsampled square size for luminance/mean sampling
  ```
  → removed
- L198:
  ```
  # Fraction of brightest pixels used for background L
  ```
  → rewritten: Fraction of the brightest pixels the background luminance is taken from.
- L200:
  ```
  # --- Color Filtering ---
  ```
  → removed
- L201:
  ```
  # Alpha channel threshold to consider a pixel opaque
  ```
  → removed
- L202:
  ```
  # Ignore near-white swatches during dominance extraction
  ```
  → removed
- L203:
  ```
  # Ignore near-black swatches during dominance extraction
  ```
  → removed
- L204:
  ```
  # RGB threshold (per channel) to trigger skip_whites
  ```
  → rewritten: Per-channel RGB thresholds for skip_whites and skip_blacks.
- L205:
  ```
  # RGB threshold (per channel) to trigger skip_blacks
  ```
  → removed
- L206:
  ```
  # Override skips if swatch covers >70%
  ```
  → rewritten: A skipped swatch still counts if it covers more than this share.
- L208:
  ```
  # --- Accent Colour Rules ---
  ```
  → removed
- L210:
  ```
  # weights for accent scoring: freq, sat, dist
  ```
  → rewritten: Weights for accent scoring: frequency, saturation, distance.
- L214:
  ```
  # Gamma curve to flatten dominance (0.5 = sqrt)
  ```
  → rewritten: Flattens dominance (0.5 is a square root).
- L215:
  ```
  # Minimum pixel share (6%) required to be an accent
  ```
  → rewritten: Minimum pixel share for an accent.
- L216:
  ```
  # Minimum RGB distance (0-441) from the dominant color
  ```
  → rewritten: Minimum RGB distance (0-441) from the dominant colour.
- L217:
  ```
  # Fast-exit standard deviation for uniform images
  ```
  → rewritten: Below this standard deviation the picture is uniform: no accent.
- L218:
  ```
  # Fast-exit if dominant covers >85%
  ```
  → rewritten: No accent when the dominant colour covers more than this share.
- L220:
  ```
  # --- Contrast & Readability ---
  ```
  → removed
- L221:
  ```
  # Default contrast target for darken, element and palette
  ```
  → rewritten: Contrast ratio target for darken, element and palette.
- L222:
  ```
  # Default element colour for the darken
  ```
  → removed
- L223:
  ```
  # Pull limits widened for 8-bit rounding, grey model
  ```
  → rewritten: Pull limits widen by this for 8-bit rounding and the grey model.
- L224:
  ```
  # The band fades out over this, frame px; skin overrides
  ```
  → rewritten: The band fades out over this, in frame px; the skin can override it.
- L225:
  ```
  # The change's right fade starts this far inside the label
  ```
  → rewritten: The change's right fade starts this far inside the label.
- L226:
  ```
  # Relative luminance of the palette's colours
  ```
  → rewritten: Relative luminance of the palette's colours.
- L227:
  ```
  # A base below this chroma is neutral: no palette
  ```
  → rewritten: A base below this chroma is neutral: no palette.
- L228:
  ```
  # The secondary is lighter...
  ```
  → rewritten: The secondary is lighter and softer (its luminance, and share of saturation).
- L229:
  ```
  # ...and softer (share of saturation)
  ```
  → removed
