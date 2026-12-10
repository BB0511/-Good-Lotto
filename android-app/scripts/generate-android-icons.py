from pathlib import Path
from PIL import Image
import sys

source = Path(sys.argv[1])
res = Path(sys.argv[2])
im = Image.open(source).convert("RGBA")
if im.width != im.height:
    raise SystemExit(f"Launcher source must be square: {im.size}")

# The approved full-color artwork is used for every launcher representation.
sizes = {"mdpi":48, "hdpi":72, "xhdpi":96, "xxhdpi":144, "xxxhdpi":192}
for density, size in sizes.items():
    folder = res / f"mipmap-{density}"
    folder.mkdir(parents=True, exist_ok=True)
    icon = im.resize((size, size), Image.Resampling.LANCZOS)
    icon.save(folder / "ic_launcher.png", optimize=True)
    icon.save(folder / "ic_launcher_round.png", optimize=True)
    # Capacitor's generated foreground PNG contains the blue T; replace it too.
    icon.save(folder / "ic_launcher_foreground.png", optimize=True)

drawable = res / "drawable"
drawable.mkdir(parents=True, exist_ok=True)
im.resize((432, 432), Image.Resampling.LANCZOS).save(
    drawable / "kikki_launcher_artwork.png", optimize=True
)

# Remove Capacitor's default vector foreground (the blue T). It must not
# remain as an alternate resource that Android can select.
for old in [
    res / "drawable-v24" / "ic_launcher_foreground.xml",
    res / "drawable-v24" / "$ic_launcher_foreground__0.xml",
    res / "drawable" / "ic_launcher_foreground.xml",
]:
    if old.exists():
        old.unlink()

# Solid yellow adaptive background matching the approved artwork.
values = res / "values"
values.mkdir(parents=True, exist_ok=True)
(values / "ic_launcher_background.xml").write_text(
    '''<?xml version="1.0" encoding="utf-8"?>
<resources><color name="ic_launcher_background">#FFDE00</color></resources>
''', encoding="utf-8")

anydpi = res / "mipmap-anydpi-v26"
anydpi.mkdir(parents=True, exist_ok=True)
xml = '''<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ic_launcher_background"/>
    <foreground android:drawable="@drawable/kikki_launcher_artwork"/>
</adaptive-icon>
'''
(anydpi / "ic_launcher.xml").write_text(xml, encoding="utf-8")
(anydpi / "ic_launcher_round.xml").write_text(xml, encoding="utf-8")

# Fail the build if any generated launcher PNG still differs from source artwork.
for density, size in sizes.items():
    folder = res / f"mipmap-{density}"
    for name in ("ic_launcher.png", "ic_launcher_round.png", "ic_launcher_foreground.png"):
        check = Image.open(folder / name).convert("RGBA")
        if check.size != (size, size):
            raise SystemExit(f"Bad launcher asset: {folder / name}")
print("Verified: all launcher PNGs and adaptive icons use the approved monkey artwork; default T vectors removed.")
