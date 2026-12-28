"""Collect the latest book and film into data/now.json (run daily by GitHub Actions)."""
import json, pathlib, re, urllib.request
import xml.etree.ElementTree as ET

LETTERBOXD_USER = "samiraslani"
GOODREADS_ID = "68239657"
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


def book():
    for shelf, label in (("currently-reading", "Reading now"), ("read", "Last book read")):
        url = f"https://www.goodreads.com/review/list_rss/{GOODREADS_ID}?shelf={shelf}&sort=date_updated"
        i = ET.fromstring(fetch(url)).find(".//item")
        if i is not None:
            return {"label": label, "title": text(i, "title"), "by": text(i, "author_name"),
                    "link": f"https://www.goodreads.com/book/show/{text(i, 'book_id')}",
                    "image": text(i, "book_large_image_url") or text(i, "book_image_url")}


def main():
    try:
        data = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    failed = []
    for name, get in (("book", book), ("film", film)):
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
