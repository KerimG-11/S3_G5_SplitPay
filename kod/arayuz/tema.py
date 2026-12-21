import tkinter.font as tkfont

RENKLER = dict(
    bg="#F8FAFC",
    surface="#FFFFFF",
    sidebar="#111922",
    sidebar_hover="#1D2B3A",
    sidebar_active="#134E4A",
    text="#0F172A",
    muted="#64748B",
    faint="#94A3B8",
    border="#E2E8F0",
    stripe="#F8FAFC",
    primary="#0D9488",
    primary_dark="#0F766E",
    primary_soft="#CCFBF1",
    danger="#DC2626",
    danger_soft="#FEE2E2",
    danger_hover="#FECACA",
    info="#2563EB",
    info_soft="#DBEAFE",
    pos="#059669",
    neg="#DC2626",
    warn="#D97706",
    warn_soft="#FEF3C7",
)

GRAFIK_RENKLERI = [
    "#0D9488", "#2563EB", "#D97706", "#7C3AED", "#DC2626", "#059669",
    "#DB2777", "#475569", "#65A30D", "#EA580C", "#0284C7", "#9333EA"
]

_family = None


def yazi_ailesi(root=None):
    """Sistemde bulunan en uygun arayüz yazı tipini seçer."""
    global _family
    if _family is None:
        try:
            have = set(tkfont.families(root))
        except Exception:
            have = set()
        for ad in ("Segoe UI", "SF Pro Text", "Inter", "Helvetica Neue", "Noto Sans", "DejaVu Sans", "Arial"):
            if ad in have:
                _family = ad
                break
        else:
            _family = "TkDefaultFont"
    return _family


def yazi_tipi(size=10, weight="normal"):
    return (yazi_ailesi(), size, weight)