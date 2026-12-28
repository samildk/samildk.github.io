"""Collect the latest film into data/now.json (run daily by GitHub Actions)."""
import json, pathlib, re, urllib.request
import xml.etree.ElementTree as ET

LETTERBOXD_USER = "samiraslani"
OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "now.json"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "samildk.github.io now-row"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def text(item, tag):
    return (item.findtext(tag) or "").strip()


def film():
    ns = "{https://letterboxd.com}"
    for i in ET.fromstring(fetch(f"https://letterboxd.com/{LETTERBOXD_USER}/rss/")).iter("item"):
        title = text(i, ns + "filmTitle")
        if not title:  # list entries are not films
            continue
        img = re.search(r'<img src="([^"]+)"', text(i, "description"))
        return {"label": "Last film watched", "title": title, "by": text(i, ns + "filmYear"),
                "link": text(i, "link"), "image": img.group(1) if img else ""}


def main():
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    failed = []
    for name, get in (("film", film),):
        try:
            result = get()
            if result:
                data[name] = result
        except Exception as e:  # keep the old entry if one service is down
            failed.append(name)
            print(f"{name}: failed ({type(e).__name__}: {getattr(e, 'code', '')})")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("saved:", ", ".join(data) or "nothing", "| failed:", ", ".join(failed) or "none")


if __name__ == "__main__":
    main()
