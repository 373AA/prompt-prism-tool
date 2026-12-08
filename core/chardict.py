# -*- coding: utf-8 -*-
"""角色名归一：把认出来的角色名对到 danbooru 上真实存在的 category=4 标签。

豆包直接给的 tag 不一定和站上一致（`saber` 少作品后缀、`miku` 少前缀、偶尔拼错），
这里按四步收敛：精确 -> 别名 -> 角色_(作品) -> 前缀取最高频的无括号基础名。

词典优先 `data/danbooru.csv`（name,category,count,aliases，随包分发）；
没有就退到 `taggers/*.csv`（WD14/PixAI 的六列格式，category 也在里面）。
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_DATA = _ROOT / "data" / "danbooru.csv"
_TAGGERS = _ROOT / "taggers"

_HAS_LETTER = re.compile(r"[a-z]")
# original / oc 不是角色名，是「没出自任何作品」，收进来会误匹配
_BAD = {"original", "oc", "original_character", "artist_request"}


def norm(s: str) -> str:
    """统一成 danbooru 的写法：小写、空格转下划线、去掉标点，保留括号和连字符。"""
    s = (s or "").strip().lower().replace(" ", "_")
    s = re.sub(r"[^a-z0-9_()\-]", "", s)
    return s.strip("_")


class CharDict:
    def __init__(self):
        self.chars: dict[str, int] = {}
        self.alias: dict[str, str] = {}
        self.src = ""
        if not self._load_data():
            self._load_taggers()

    def _add(self, name: str, count: int, aliases: str = ""):
        t = norm(name)
        if not t or not _HAS_LETTER.search(t) or t in _BAD:
            return
        if count > self.chars.get(t, 0):
            self.chars[t] = count
        for a in (aliases or "").split(","):
            a = norm(a)
            if a and a != t and a not in self.alias:
                self.alias[a] = t

    def _load_data(self) -> bool:
        if not _DATA.is_file():
            return False
        try:
            with io.open(_DATA, encoding="utf-8", errors="replace", newline="") as f:
                for row in csv.reader(f):
                    if len(row) < 3:
                        continue
                    try:
                        if int(row[1]) != 4:        # 只要角色，作品/画师/普通标签都不收
                            continue
                        cnt = int(row[2] or 0)
                    except ValueError:
                        continue
                    self._add(row[0], cnt, row[3] if len(row) > 3 else "")
        except OSError:
            return False
        if self.chars:
            self.src = _DATA.name
        return bool(self.chars)

    def _load_taggers(self) -> bool:
        """兜底：用已装反推模型的标签表（id,tag_id,name,category,count,ips）。"""
        if not _TAGGERS.is_dir():
            return False
        for p in sorted(_TAGGERS.glob("*.csv")):
            try:
                with io.open(p, encoding="utf-8", errors="replace", newline="") as f:
                    for row in csv.reader(f):
                        if len(row) < 5:
                            continue
                        try:
                            if int(row[3]) != 4:
                                continue
                            cnt = int(row[4] or 0)
                        except ValueError:
                            continue
                        self._add(row[2], cnt)
            except OSError:
                continue
            if self.chars:
                self.src = p.name
                return True
        return False

    # ------------------------------------------------------------------ 匹配
    def _hit(self, tag: str, how: str) -> dict:
        return {"tag": tag, "how": how, "count": self.chars.get(tag, 0)}

    def normalize(self, character: str = "", tag: str = "", work: str = "") -> dict:
        c, t, w = norm(character), norm(tag), norm(work)

        # 1 精确：豆包给的 tag 或角色名本身就是标准写法
        for x in (t, c):
            if x and x in self.chars:
                return self._hit(x, "exact")

        # 2 别名：saber -> saber_(fate)、black_saber -> saber_alter
        for x in (t, c):
            if x and x in self.alias:
                return self._hit(self.alias[x], "alias")

        # 3 角色_(作品)：同名角色靠作品名消歧；作品名也认首字母缩写（sword art online -> sao）
        if w:
            parts = [p for p in w.split("_") if p]
            works = {w, parts[0] if parts else w}
            if len(parts) > 1:
                works.add("".join(p[0] for p in parts))
            for base in (c, t):
                if not base:
                    continue
                for x in works:
                    for cand in (f"{base}_({x})", f"{base}_{x}"):
                        if cand in self.chars:
                            return self._hit(cand, "combo")

        # 4 前缀：优先无括号的基础名，没有就取最高频的「角色_(作品)」形态
        for base in (c, t):
            if not base:
                continue
            pre = base + "_"
            best, best_n, best_p, best_pn = "", 0, "", 0
            for name, cnt in self.chars.items():
                if not name.startswith(pre):
                    continue
                if "(" in name:
                    if cnt > best_pn:
                        best_p, best_pn = name, cnt
                elif cnt > best_n:
                    best, best_n = name, cnt
            if best and best_n >= 1000:
                return self._hit(best, "prefix")
            if best_p and best_pn >= 1000:
                return self._hit(best_p, "prefix")

        return {"tag": "", "how": "miss", "count": 0}


_DICT: CharDict | None = None


def get() -> CharDict | None:
    """懒加载单例；词典文件都找不到时返回 None，调用方按未校验处理。"""
    global _DICT
    if _DICT is None:
        try:
            _DICT = CharDict()
        except Exception:  # noqa: BLE001
            _DICT = False
    return _DICT or None


def normalize(character: str = "", tag: str = "", work: str = "") -> dict:
    d = get()
    if not d:
        return {"tag": "", "how": "nodict", "count": 0}
    return d.normalize(character, tag, work)


def info() -> dict:
    d = get()
    return {"count": len(d.chars) if d else 0,
            "alias": len(d.alias) if d else 0,
            "src": d.src if d else ""}