"""Telegram bot that updates this website. Run by .github/workflows/telegram-bot.yml.

Only the account in TELEGRAM_OWNER_ID can change anything.
This repository is public, so nothing from a message is ever printed to the log.
"""
import datetime, html, io, json, os, pathlib, re, subprocess, time, urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
OWNER = os.environ.get("TELEGRAM_OWNER_ID", "").strip()
SITE = "https://samildk.github.io/"
HELP = """What I can do:

Add a photo: send it (as a File for best quality) with the caption
photo 2 Sunset in Tehran
(2 is the section number, see /sections)

Replace your CV: send the PDF with the caption
cv  (academic CV)  or  cv-ds  (data science CV)

Change your song:
/song Street Spirit - Radiohead

/undo  takes back my last change
Everything you send this way becomes public on your website.
I check for messages every few minutes, so please be patient."""


class Problem(Exception):
    """A message for the owner explaining why nothing was changed."""


def api(method, **params):
    data = urllib.parse.urlencode(params).encode()
    with fetch(f"https://api.telegram.org/bot{TOKEN}/{method}", data) as r:
        return json.load(r)["result"]


def fetch(url, data=None):
    """Open a URL, trying again if the connection drops."""
    for attempt in range(4):
        try:
            return urllib.request.urlopen(url, data, timeout=120)
        except urllib.error.HTTPError:
            raise  # Telegram answered, so asking again won't help
        except OSError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))


def download(file_id):
    path = api("getFile", file_id=file_id)["file_path"]
    with fetch(f"https://api.telegram.org/file/bot{TOKEN}/{path}") as r:
        return r.read()


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def sections():
    page = (ROOT / "photography.html").read_text(encoding="utf-8")
    found = re.finditer(r'<h2>([^<]+)</h2>\s*<div class="masonry">', page)
    return [(html.unescape(m.group(1)).strip(), m.end()) for m in found]


def add_photo(data, words, name):
    from PIL import Image, ImageOps
    parts = words.split(maxsplit=1)
    found = sections()
    if not parts or not parts[0].isdigit() or not 1 <= int(parts[0]) <= len(found):
        raise Problem("Write the caption like this: photo 2 My caption. Send /sections for the numbers.")
    title, where = found[int(parts[0]) - 1]
    caption = parts[1].strip() if len(parts) > 1 else title
    try:
        picture = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:
        raise Problem("I can't read that picture. Please send a JPG, PNG or WebP.")
    picture.thumbnail((1600, 1600))
    target = ROOT / "image" / "uploads" / f"{name}.webp"
    target.parent.mkdir(parents=True, exist_ok=True)
    picture.save(target, "WEBP", quality=82)  # saved without EXIF, so no GPS location
    text = html.escape(caption)
    figure = (f'\n<figure class="masonry-item">\n<img alt="{text}" decoding="async" height="{picture.height}" '
              f'loading="lazy" src="image/uploads/{name}.webp" width="{picture.width}"/>\n'
              f"<figcaption>{text}</figcaption>\n</figure>")
    page = ROOT / "photography.html"
    old = page.read_text(encoding="utf-8")
    page.write_text(old[:where] + figure + old[where:], encoding="utf-8")
    return [page, target], f"Added your photo to {title}.", "photography.html"


def replace_cv(data, kind):
    if not data.startswith(b"%PDF"):
        raise Problem("The CV must be a PDF file.")
    target = ROOT / ("cv.pdf" if kind == "cv" else "Samira_Aslani.pdf")
    target.write_bytes(data)
    return [target], f"Replaced {'your academic CV' if kind == 'cv' else 'your data science CV'}.", target.name


def set_song(words):
    title, sep, artist = words.rpartition(" - ")
    if not sep or not title.strip() or not artist.strip():
        raise Problem("Write it like this: /song Street Spirit - Radiohead")
    title, artist = title.strip(), artist.strip()
    path = ROOT / "data" / "now.json"
    now = json.loads(path.read_text(encoding="utf-8"))
    link = f"https://www.last.fm/music/{urllib.parse.quote_plus(artist)}/_/{urllib.parse.quote_plus(title)}"
    now["playing"] = {"label": "Singing & playing on guitar", "title": title, "by": artist, "link": link, "image": ""}
    path.write_text(json.dumps(now, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return [path], f"Your song is now {title} by {artist}.", "Hobbies.html"


def undo():
    log = git("log", "--format=%H%x00%s%x00%b%x01")
    reverted = set(re.findall(r"This reverts commit ([0-9a-f]{40})", log))
    for entry in log.split("\x01"):
        sha, _, rest = entry.strip().partition("\x00")
        if rest.startswith("bot: ") and sha not in reverted:
            try:
                git("revert", "--no-edit", sha)
            except subprocess.CalledProcessError:
                git("revert", "--abort")
                raise Problem("I can't undo that safely, because the file changed later.")
            return "Undone."
    raise Problem("There is nothing to undo.")


def publish():
    git("pull", "--rebase", "origin", "main")
    git("push", "origin", "HEAD:main")


def handle(message, update_id):
    """Do what one message asks. Returns (reply, changed)."""
    words = (message.get("text") or message.get("caption") or "").strip()
    command, _, rest = words.partition(" ")
    command = command.lower().lstrip("/")
    attached = message.get("document") or (message.get("photo") or [None])[-1]
    if command == "sections":
        return "\n".join(f"{n}. {t}" for n, (t, _) in enumerate(sections(), 1)), False
    if command == "undo":
        return undo(), True
    if command == "song":
        files, done, page = set_song(rest.strip())
    elif command in ("photo", "cv", "cv-ds"):
        if not attached:
            raise Problem("Attach the file and write the command in its caption.")
        if attached.get("file_size", 0) > 20_000_000:
            raise Problem("Telegram bots can only receive files up to 20 MB.")
        data = download(attached["file_id"])
        if command == "photo":
            name = f"{datetime.date.today():%Y%m%d}-{update_id}"
            files, done, page = add_photo(data, rest.strip(), name)
        else:
            files, done, page = replace_cv(data, command)
    else:
        return HELP, False
    git("add", *[str(f) for f in files])
    if not git("diff", "--cached", "--name-only").strip():
        return "That is already on your website.", False
    git("commit", "-m", f"bot: {command}")
    return f"{done}\nIt will be live in a few minutes: {SITE}{page}", True


def main():
    if not TOKEN:
        print("No TELEGRAM_BOT_TOKEN secret yet; nothing to do.")
        return
    git("config", "user.name", "github-actions[bot]")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    changes = 0
    updates = api("getUpdates", timeout=0)
    for update in updates:
        uid = update["update_id"]
        message = update.get("message")
        if message and message["chat"]["type"] == "private":
            chat, sender = message["chat"]["id"], str(message["from"]["id"])
            if not OWNER:
                api("sendMessage", chat_id=chat, text=f"Your Telegram ID is {sender}\nSave it as the secret TELEGRAM_OWNER_ID.")
            elif sender == OWNER:
                try:
                    reply, changed = handle(message, uid)
                    if changed:
                        publish()
                        changes += 1
                except Problem as problem:
                    reply = str(problem)
                except Exception as error:
                    print("failed:", type(error).__name__)
                    reply = "Something went wrong and nothing was published. Please try again."
                    try:  # drop half-made changes so they can't join the next one
                        git("fetch", "origin", "main")
                        git("reset", "--hard", "origin/main")
                        git("clean", "-fd", "image/uploads")
                    except subprocess.CalledProcessError:
                        pass
                api("getUpdates", offset=uid + 1, timeout=0)  # mark as done before replying
                api("sendMessage", chat_id=chat, text=reply)
    # skip anything left over (strangers, group messages)
    if updates:
        api("getUpdates", offset=updates[-1]["update_id"] + 1, timeout=0)
    print("changes:", changes)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            out.write(f"changed={'yes' if changes else 'no'}\n")


if __name__ == "__main__":
    main()
