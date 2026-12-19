"""Local-only site editor. HTTP checks are never configured by untrusted dashboard viewers."""

import json
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from urllib.parse import urlsplit

path = Path(__file__).resolve().parent / "data" / "sites.json"
path.parent.mkdir(exist_ok=True)
root = tk.Tk()
root.title("PulseOps 2.0   /   Monitored websites")
root.geometry("690x510")
root.minsize(540, 460)
frame = ttk.Frame(root, padding=20)
frame.pack(fill="both", expand=True)
ttk.Label(frame, text="Website health checks", font=("Segoe UI", 17, "bold")).pack(
    anchor="w"
)
ttk.Label(
    frame,
    text="Use only your own or authorised endpoints. Each URL is checked every 3 seconds.",
).pack(anchor="w", pady=8)
sites = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
listing = tk.Listbox(frame, height=7, exportselection=False)
listing.pack(fill="both", expand=True)


def draw():
    listing.delete(0, "end")
    for name, url in sites.items():
        listing.insert("end", name + "   |   " + url)


draw()


def field(text):
    ttk.Label(frame, text=text).pack(anchor="w", pady=4)
    entry = ttk.Entry(frame)
    entry.pack(fill="x")
    return entry


name = field("Service name")
url = field("Health URL including https://")


def add():
    n, u = name.get().strip(), url.get().strip()
    try:
        parts = urlsplit(u)
        if (
            not re.fullmatch("[A-Za-z0-9][A-Za-z0-9 _-]{0,31}", n)
            or n == "Checkout API"
        ):
            raise ValueError(
                "Use 1–32 letters, digits, spaces, underscores or hyphens. Begin with a letter or digit."
            )
        if len(sites) >= 12 and n not in sites:
            raise ValueError("12 site maximum")
        if (
            parts.scheme not in ("https", "http")
            or not parts.hostname
            or parts.username is not None
            or parts.fragment
            or parts.query
            or " " in u
        ):
            raise ValueError(
                "Use a full HTTP or HTTPS address without credentials, spaces, queries or fragments."
            )
        if parts.port == 0:
            raise ValueError("Invalid port")
        sites[n] = u
        draw()
        name.delete(0, "end")
        url.delete(0, "end")
    except ValueError as exc:
        messagebox.showerror("Check entry", str(exc))


def remove():
    if listing.curselection():
        del sites[list(sites)[listing.curselection()[0]]]
        draw()


def save():
    path.write_text(json.dumps(sites, indent=2), encoding="utf-8")
    messagebox.showinfo("Saved", "Restart PulseOps to apply these checks.")
    root.destroy()


bar = ttk.Frame(frame)
bar.pack(fill="x", pady=15)
for text, fn in [
    ("Add or update", add),
    ("Remove selected", remove),
    ("Save and close", save),
]:
    ttk.Button(bar, text=text, command=fn).pack(side="left", padx=5)
ttk.Label(
    frame, text="Resolve tickets before removing a service. The demo stays available."
).pack(anchor="w")
root.mainloop()
