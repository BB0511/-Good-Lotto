from pathlib import Path
from PIL import Image, ImageStat
import sys

source = Path(sys.argv[1])
res = Path(sys.argv[2])
im = Image.open(source).convert("RGBA")
if im.width != im.height:
    raise SystemExit(f"Launcher source must be square: {im.size}")

# Match the adaptive-icon background to the source artwork's corner color.
px = im.load()
samples = [px[2,2], px[im.width-3,2], px[2,im.height-3], px[im.width-3,im.height-3]]
opaque = [p for p in samples if p[3] > 240]
if opaque:
    bg = tuple(round(sum(p[i] for p in opaque)/len(opaque)) for i in range(3))
else:
    bg = (255, 216, 61)

sizes = {"mdpi":48, "hdpi":72, "xhdpi":96, "xxhdpi":144, "xxxhdpi":192}
for density, size in sizes.items():
    folder = res / f"mipmap-{density}"
    folder.mkdir(parents=True, exist_ok=True)
    icon = im.resize((size, size), Image.Resampling.LANCZOS)
    icon.save(folder / "ic_launcher.png", optimize=True)
    icon.save(folder / "ic_launcher_round.png", optimize=True)

# Keep the Play Store artwork at full scale. The source already has a solid
# yellow background and its important artwork is centered; Android applies
# the launcher mask to the outer corners. Shrinking the whole square into the
# 66% safe zone made the monkey visibly too small compared with the store icon.
fg_size = 432
foreground = im.resize((fg_size, fg_size), Image.Resampling.LANCZOS)
drawable = res / "drawable"
drawable.mkdir(parents=True, exist_ok=True)
foreground.save(drawable / "ic_launcher_foreground.png", optimize=True)

anydpi = res / "mipmap-anydpi-v26"
anydpi.mkdir(parents=True, exist_ok=True)
xml = '''<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ic_launcher_background"/>
    <foreground android:drawable="@drawable/ic_launcher_foreground"/>
</adaptive-icon>
'''
(anydpi / "ic_launcher.xml").write_text(xml, encoding="utf-8")
(anydpi / "ic_launcher_round.xml").write_text(xml, encoding="utf-8")

values = res / "values"
values.mkdir(parents=True, exist_ok=True)
(values / "ic_launcher_background.xml").write_text(
    f'''<?xml version="1.0" encoding="utf-8"?>
<resources><color name="ic_launcher_background">#{bg[0]:02X}{bg[1]:02X}{bg[2]:02X}</color></resources>
''', encoding="utf-8")
print(f"Generated launcher icons from {source} (adaptive background #{bg[0]:02X}{bg[1]:02X}{bg[2]:02X})")
