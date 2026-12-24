"""
Safe zone shared by Instagram Reels and TikTok (9:16), as fractions of the frame.

One video must work on both apps, so these are the strictest of the two:
- top 12 %: IG header / TikTok search bar
- right 15 %: like / comment / share column
- 60-76 %: caption and comment overlay band (visuals only, no key text)
- below 76 %: username, caption, comment box (nothing important)
Subtitles, titles and faces go inside SAFE. Same numbers live in tools/zonas_seguras.json.
"""

SAFE = {"left": 0.055, "right": 0.85, "top": 0.12, "bottom": 0.60}
COMMENTS_BAND = {"top": 0.60, "bottom": 0.76}

# Subtitles: bottom-anchored just above the comment band, centered in the safe width.
SUBTITLE_BOTTOM = 0.56  # karaoke centers here (\an5), so keep room above 0.60


def is_vertical(width: int, height: int) -> bool:
    return height > width


def subtitle_anchor(width: int, height: int) -> tuple:
    """(x, y) for an ASS \\pos with bottom-center alignment."""
    x = int(width * (SAFE["left"] + SAFE["right"]) / 2)
    y = int(height * SUBTITLE_BOTTOM)
    return x, y


def subtitle_margins(width: int) -> tuple:
    """(margin_l, margin_r) so wrapped lines never reach the button column."""
    return int(width * SAFE["left"]), int(width * (1 - SAFE["right"]))
