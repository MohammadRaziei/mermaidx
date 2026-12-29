"""Register the same bundled font faces for layout and rasterization."""

from functools import lru_cache
from pathlib import Path

import novasvg.fonts as _fonts

FAMILY = "DejaVu Sans"

# Mermaid's SVG asks for these families instead of the face used for layout.
# Give each the very same font so wrapping does not depend on the host.
_ALIASES = (
    "Recursive Variable", "trebuchet ms", "Trebuchet MS", "verdana", "Verdana", "arial", "Arial",
    "helvetica", "Helvetica", "sans-serif",
)


@lru_cache(maxsize=None)
def register_fonts(directory: Path = Path(__file__).parent / "assets" / "fonts") -> None:
    # The native file loader can silently fail on non-ASCII Windows paths.
    # Let Python open each file once and pass the bytes to novasvg's process-wide cache.
    regular = (directory / "DejaVuSans.ttf").read_bytes()
    bold = (directory / "DejaVuSans-Bold.ttf").read_bytes()
    mono = (directory / "DejaVuSansMono.ttf").read_bytes()
    for family in (FAMILY, *_ALIASES):
        _fonts.add_font_face_from_data(family, False, False, regular)
        _fonts.add_font_face_from_data(family, True, False, bold)
    for family in ("monospace", "DejaVu Sans Mono"):
        _fonts.add_font_face_from_data(family, False, False, mono)
