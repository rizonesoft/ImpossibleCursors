"""Draft tile. Polish this object once for all its users."""
PARAMS = {'width': (12, 24), 'stroke': (1.6, 4)}


def draw(prefix, *, width=18, stroke=3):
    half = width / 2
    gradient = f'<linearGradient id="{prefix}-light" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="palette:logo.blue.mid"/><stop offset="1" stop-color="palette:logo.blue.dark"/></linearGradient>'
    body = f"""<rect x="4" y="4" width="40" height="40" rx="9" fill="url(#{prefix}-light)"/>
<path d="M{24-half:g} 24h{width:g}M24 {24-half:g}v{width:g}" fill="none" stroke="palette:paper.white" stroke-width="{stroke:g}" stroke-linecap="round"/>"""
    return gradient, body
