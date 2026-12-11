# Third-party notices

ScreenDeck is MIT licensed. It depends on these libraries at runtime:

| Library | License | Use |
|---|---|---|
| [Pillow](https://python-pillow.org/) | HPND | image rendering and JPEG encoding |
| [psutil](https://github.com/giampaolo/psutil) | BSD-3-Clause | CPU, memory and disk metrics |
| [pyusb](https://github.com/pyusb/pyusb) | BSD-3-Clause | USB access for panel drivers |

Development-only tools: pytest (MIT), ruff (MIT), hatchling (MIT).

## Protocol knowledge

The LY USB protocol used by Thermalright panels was documented by public
open-source projects, among them `thermalright-trcc-linux`, `Open Trofeo LCD`
and `trufo-lcd`. Those projects are GPL-3. No source code from them is copied
into ScreenDeck: `screendeck/devices/ly.py` is an independent implementation
written against the observed frame format. If you reuse their code instead,
that file must carry the GPL-3 license.

Panel and product names are trademarks of their owners and are used only to
describe compatibility.

## Sample photography

The sample photo used in `docs/screens/sample-photo.jpg` and embedded in the
photo-frame theme previews (`docs/screens/*-cinema.png`) is provided under CC0:

| File | Title & Author | Source | License |
|---|---|---|---|
| `docs/screens/sample-photo.jpg` | *Lake Mountain Landscape* by Bonnie Moreland (ISO Republic) | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Lake_Mountain_Landscape.jpg) ([original](https://isorepublic.com/photo/lake-mountain-landscape/)) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/deed.en) |
