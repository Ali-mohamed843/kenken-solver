"""Shared look of the application: colours, fonts, ttk styles and a few small widget helpers.

Every other GUI file imports from here, so the whole program uses one palette and one font.
"""
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

COLORS = {
    # surfaces
    "bg": "#EEF1F6",          # window background (cool light grey-blue)
    "card": "#FFFFFF",        # cards, board background
    "tile": "#F3F5FA",        # small metric tiles inside cards
    "line": "#D9DEEA",        # hairlines and card borders
    # text
    "ink": "#1B2540",         # main text (deep navy)
    "ink_soft": "#4A5578",
    "muted": "#8791AB",
    # brand accent (teal)
    "accent": "#0E9F8E",
    "accent_dark": "#0A7C6F",
    "accent_soft": "#DDF4F0",
    # states
    "danger": "#C93C3C",
    "danger_soft": "#FBDADA",
    "ok": "#2F9E5B",
    "ok_soft": "#D5F2E0",
    "select": "#FFD866",
    # header bar
    "header": "#1B2540",
    "header_line": "#3A4668",
    "header_hover": "#27345A",
    "header_sub": "#9AA6C7",
}

PREFERRED_FONTS = ("Segoe UI", "SF Pro Text", "Helvetica Neue", "Ubuntu", "Noto Sans", "DejaVu Sans")
FAMILY = "Helvetica"


def font(size, weight="normal"):
    """Return a Tk font tuple using the family chosen in apply_theme()."""
    return (FAMILY, size, weight)


def pick_font_family(root):
    available = set(tkfont.families(root))
    for name in PREFERRED_FONTS:
        if name in available:
            return name
    return "Helvetica"


def blend(first_color, second_color, amount):
    """Mix two '#rrggbb' colours; amount=0 gives the first colour, amount=1 the second."""
    first = [int(first_color[index:index + 2], 16) for index in (1, 3, 5)]
    second = [int(second_color[index:index + 2], 16) for index in (1, 3, 5)]
    mixed = [round(a + (b - a) * amount) for a, b in zip(first, second)]
    return "#{:02x}{:02x}{:02x}".format(*mixed)


def _flat_button(style, name, background, foreground, border, hover, pressed,
                 disabled_background, disabled_foreground, weight="normal"):
    style.configure(name, background=background, foreground=foreground, bordercolor=border,
                    lightcolor=background, darkcolor=background, focuscolor=background,
                    focusthickness=0, padding=(12, 6), relief="flat", width=0, anchor="center",
                    font=font(10, weight))
    style.map(name,
              background=[("disabled", disabled_background), ("pressed", pressed), ("active", hover)],
              foreground=[("disabled", disabled_foreground)],
              bordercolor=[("disabled", disabled_background), ("active", hover)],
              lightcolor=[("disabled", disabled_background), ("pressed", pressed), ("active", hover)],
              darkcolor=[("disabled", disabled_background), ("pressed", pressed), ("active", hover)])


def apply_theme(root):
    """Pick a font, switch ttk to the 'clam' theme and restyle every widget type we use."""
    global FAMILY
    FAMILY = pick_font_family(root)
    colors = COLORS
    root.configure(bg=colors["bg"])
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=colors["bg"], foreground=colors["ink"], font=font(10),
                    bordercolor=colors["line"], troughcolor=colors["line"], focuscolor=colors["bg"])

    # frames and labels
    style.configure("TFrame", background=colors["bg"])
    style.configure("Card.TFrame", background=colors["card"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["ink"])
    style.configure("Muted.TLabel", background=colors["bg"], foreground=colors["muted"])
    style.configure("Card.TLabel", background=colors["card"], foreground=colors["ink"])
    style.configure("CardMuted.TLabel", background=colors["card"], foreground=colors["muted"],
                    font=font(9))
    style.configure("CardBold.TLabel", background=colors["card"], foreground=colors["ink"],
                    font=font(10, "bold"))

    # buttons: neutral, accent (main action), stop (destructive), header (on the dark bar)
    _flat_button(style, "TButton", "#F6F8FC", colors["ink"], "#C5CCDD", "#EAF0FA",
                 colors["accent_soft"], colors["bg"], colors["muted"])
    style.map("TButton", bordercolor=[("disabled", colors["line"]), ("active", colors["accent"])])
    _flat_button(style, "Accent.TButton", colors["accent"], "#FFFFFF", colors["accent"],
                 colors["accent_dark"], colors["accent_dark"], "#A9DDD6", "#FFFFFF", "bold")
    _flat_button(style, "Stop.TButton", colors["card"], colors["danger"], colors["danger_soft"],
                 colors["danger_soft"], colors["danger_soft"], colors["bg"], colors["muted"])
    _flat_button(style, "Header.TButton", colors["header"], "#FFFFFF", colors["header_line"],
                 colors["header_hover"], colors["header_hover"], colors["header"], colors["header_sub"])

    # inputs
    style.configure("TCombobox", fieldbackground=colors["card"], background=colors["card"],
                    foreground=colors["ink"], bordercolor=colors["line"], lightcolor=colors["card"],
                    darkcolor=colors["card"], arrowcolor=colors["ink_soft"], padding=5,
                    selectbackground=colors["card"], selectforeground=colors["ink"])
    style.map("TCombobox", fieldbackground=[("readonly", colors["card"])],
              bordercolor=[("focus", colors["accent"])], arrowcolor=[("disabled", colors["muted"])],
              foreground=[("disabled", colors["muted"])])
    style.configure("TSpinbox", fieldbackground=colors["card"], background=colors["card"],
                    foreground=colors["ink"], bordercolor=colors["line"], lightcolor=colors["card"],
                    darkcolor=colors["card"], arrowcolor=colors["ink_soft"], padding=4)
    style.map("TSpinbox", bordercolor=[("focus", colors["accent"])])
    root.option_add("*TCombobox*Listbox.font", font(10))
    root.option_add("*TCombobox*Listbox.selectBackground", colors["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

    style.configure("Card.TCheckbutton", background=colors["card"], foreground=colors["ink"],
                    focuscolor=colors["card"], indicatorcolor=colors["card"],
                    indicatorbackground=colors["card"])
    style.configure("Card.TCheckbutton", indicatorforeground="#FFFFFF", indicatormargin=(0, 0, 4, 0))
    style.map("Card.TCheckbutton", background=[("active", colors["card"])],
              indicatorbackground=[("selected", colors["accent"]), ("!selected", colors["card"])],
              indicatorcolor=[("selected", colors["accent"])],
              indicatorforeground=[("selected", "#FFFFFF"), ("!selected", colors["card"])])

    # table
    style.configure("Treeview", background=colors["card"], fieldbackground=colors["card"],
                    foreground=colors["ink"], rowheight=26, borderwidth=0, relief="flat",
                    font=font(9))
    style.map("Treeview", background=[("selected", colors["accent_soft"])],
              foreground=[("selected", colors["ink"])])
    style.configure("Treeview.Heading", background=colors["tile"], foreground=colors["ink_soft"],
                    relief="flat", borderwidth=0, padding=(6, 6), font=font(9, "bold"))
    style.map("Treeview.Heading", background=[("active", colors["line"])])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # no outer border

    # progress bar and scrollbar
    style.configure("Horizontal.TProgressbar", troughcolor=colors["line"], background=colors["accent"],
                    bordercolor=colors["line"], lightcolor=colors["accent"], darkcolor=colors["accent"],
                    thickness=8)
    style.configure("Vertical.TScrollbar", background=colors["line"], troughcolor=colors["card"],
                    bordercolor=colors["card"], arrowcolor=colors["ink_soft"],
                    lightcolor=colors["line"], darkcolor=colors["line"], relief="flat")
    style.map("Vertical.TScrollbar", background=[("active", colors["muted"])])


def make_card(parent, title=None, padding=12):
    """A white panel with a thin border. Returns (outer, inner): pack outer, put widgets in inner.

    If a title is given, outer.title_label is the Label showing it (so it can be changed later).
    """
    outer = tk.Frame(parent, bg=COLORS["card"], highlightbackground=COLORS["line"], highlightthickness=1)
    if title is not None:
        outer.title_label = tk.Label(outer, text=title, bg=COLORS["card"], fg=COLORS["ink"],
                                     font=font(10, "bold"), anchor="w")
        outer.title_label.pack(fill="x", padx=padding, pady=(padding - 2, 0))
    inner = tk.Frame(outer, bg=COLORS["card"])
    inner.pack(fill="both", expand=True, padx=padding, pady=padding)
    return outer, inner


def make_divider(parent, background=None):
    """A 1-pixel vertical line used to separate groups of controls."""
    return tk.Frame(parent, width=1, bg=background or COLORS["line"])
