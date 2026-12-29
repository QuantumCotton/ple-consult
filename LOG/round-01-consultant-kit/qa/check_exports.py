"""Optional independent read-back. Requires ezdxf."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
import ezdxf
from PIL import Image

total = 0
for d in Path(sys.argv[1]).glob("*/*.dxf"):
    t = json.loads(d.with_suffix(".json").read_text())
    s = ET.parse(d.with_suffix(".svg"))
    z = ezdxf.readfile(d)
    assert z.units == 0
    assert len(z.modelspace()) == len(s.getroot()) == len(t["lines"])
    x, y, r, b = t["box"]
    for e, (a, c, k, h, w) in zip(z.modelspace(), t["lines"]):
        assert (
            abs(e.dxf.start.x - (a - x)) < 1e-5 and abs(e.dxf.start.y - (b - c)) < 1e-5
        )
        assert abs(e.dxf.end.x - (k - x)) < 1e-5 and abs(e.dxf.end.y - (b - h)) < 1e-5
    im = Image.open(d.parent / (d.stem + "-proof.png"))
    assert im.size == (2 * (r - x), 3 * (b - y + 24))
    im.verify()
    total += 1
assert total > 0
print("Verified region sets", total)
