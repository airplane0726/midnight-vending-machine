"""表紙・静止画（storyengine.cover の既定の字体）を使うテストの前提。

字体が無い環境では、コードの不具合ではなく環境の不足としてはっきり「スキップ」と表示する。
（字体を差し替えると承認済みの表紙・投稿版の見た目が変わるため、字体は変えない。）
"""
from __future__ import annotations

import unittest
from pathlib import Path

from storyengine.publish import FONT_DEFAULT

requires_cover_font = unittest.skipUnless(
    Path(FONT_DEFAULT).exists(),
    f"表紙・静止画用の字体 {FONT_DEFAULT} がない環境（apt の fonts-ipafont-gothic で入る）。コードの不具合ではない")
