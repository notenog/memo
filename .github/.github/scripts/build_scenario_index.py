#!/usr/bin/env python3
"""docs/scenario/*.html の <meta> から index.json を生成する。

- 一覧ページ(scenario_list.html)は、この index.json を1回読むだけで動く。
- 本文に base64 で埋め込まれた画像は、軽いサムネイル(webp)に切り出して
  docs/scenario/thumbs/ に保存し、index.json からはそのパスを参照する。
- 更新日時は git の最終コミット日時(committer date)。
"""
import base64
import json
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path

from bs4 import BeautifulSoup
from PIL import Image

FOLDER = Path("docs/scenario")
THUMB_DIR = FOLDER / "thumbs"
THUMB_MAX = 640          # サムネイルの長辺(px)
THUMB_QUALITY = 80
EXCLUDE = {"index.html", "404.html"}   # 一覧に載せないファイル名


def meta(doc, name):
    tag = doc.find("meta", attrs={"name": name})
    return (tag.get("content") or "") if tag else ""


def updated_at(path):
    out = subprocess.run(
        ["git", "log", "-1", "--format=%cI", "--", str(path)],
        capture_output=True, text=True,
    ).stdout.strip()
    return out or None


def save_thumb(data_uri, stem):
    """data URI を縮小して thumbs/ に保存し、scenario フォルダからの相対パスを返す。"""
    m = re.match(r"data:image/[\w.+-]+;base64,(.*)", data_uri, re.S)
    if not m:
        return None
    try:
        img = Image.open(BytesIO(base64.b64decode(m.group(1))))
        img.load()
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA" if "A" in img.mode else "RGB")
        img.thumbnail((THUMB_MAX, THUMB_MAX))
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        out = THUMB_DIR / f"{stem}.webp"
        img.save(out, "WEBP", quality=THUMB_QUALITY, method=6)
        return f"thumbs/{out.name}"
    except Exception as e:  # 壊れた画像・非対応形式
        print(f"  ! サムネイル作成に失敗 ({stem}): {e}", file=sys.stderr)
        return None


def pick_image(doc, stem):
    """優先順位: scenario-thumb(URL) > scenario-thumb-index(番号) > 本文の最初の画像"""
    src = meta(doc, "scenario-thumb").strip()
    if not src:
        imgs = doc.find_all("img")
        try:
            idx = int(meta(doc, "scenario-thumb-index") or "0")
        except ValueError:
            idx = 0
        if idx > 0 and idx <= len(imgs):
            src = imgs[idx - 1].get("src") or ""
        elif imgs:
            src = imgs[0].get("src") or ""
    if not src:
        return None
    if src.startswith("data:"):
        return save_thumb(src, stem)
    return src  # http(s) URL、または scenario フォルダからの相対パス


def main():
    # 古いサムネイルを掃除(元HTMLが消えた/画像が変わった場合に残さない)
    if THUMB_DIR.exists():
        for f in THUMB_DIR.glob("*.webp"):
            f.unlink()

    items = []
    for path in sorted(FOLDER.glob("*.html")):
        if path.name in EXCLUDE:
            continue
        print(f"* {path.name}")
        doc = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")

        page_title = meta(doc, "scenario-title") or path.stem
        title = meta(doc, "scenario-list-title") or page_title
        system = meta(doc, "scenario-genre").strip() or "その他"
        ratings = [t.strip() for t in re.split(r"[,、]", meta(doc, "scenario-rating")) if t.strip()]

        items.append({
            "name": path.name,
            "title": title,
            "system": system,
            "description": meta(doc, "scenario-description"),
            "ratings": ratings,
            "image": pick_image(doc, path.stem),
            "updatedAt": updated_at(path),
        })

    out = FOLDER / "index.json"
    out.write_text(
        json.dumps({"scenarios": items}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{len(items)} 件を {out} に書き出しました")


if __name__ == "__main__":
    main()
