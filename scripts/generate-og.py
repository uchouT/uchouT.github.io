#!/usr/bin/env python3
"""Render Serene's generated OG covers from Zola's finished HTML using Takumi."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
from html import escape
from html.parser import HTMLParser
import mimetypes
from pathlib import Path
import re
import shutil
import string
import subprocess
import sys
import tomllib
import unicodedata
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache/og"
FONT_FACE = re.compile(r"@font-face\s*\{[^{}]*\}", re.I)
CSS_URL = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)")


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.tags = []
        self.styles = []
        self.stylesheets = []
        self.lang = ""
        self.published = ""
        self.generated = False
        self.in_style = False
        self.in_published = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang", "")
        elif tag == "meta":
            key = attrs.get("property", attrs.get("name", ""))
            value = attrs.get("content", "")
            self.meta[key] = value
            if key == "article:tag":
                self.tags.append(value)
            if key == "og:image" and attrs.get("data-takumi") == "true":
                self.generated = True
        elif tag == "style":
            self.in_style = True
        elif tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(attrs["href"])
        elif tag == "span" and attrs.get("id") == "publish":
            self.in_published = True

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        elif tag == "span":
            self.in_published = False

    def handle_data(self, text):
        if self.in_style:
            self.styles.append(text)
        if self.in_published:
            self.published += text


def download(url):
    suffix = Path(urlsplit(url).path).suffix or ".css"
    path = CACHE / "assets" / (hashlib.sha256(url.encode()).hexdigest()[:24] + suffix)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                request = Request(url, headers={"User-Agent": "uchout-blog-og/1.0"})
                with urlopen(request, timeout=20) as response:
                    data = response.read()
                path.write_bytes(data)
                break
            except OSError:
                if attempt == 2:
                    raise
    return path


def covers_text(face, codepoints):
    match = re.search(r"unicode-range\s*:\s*([^;]+)", face, re.I)
    if not match:
        return True
    for value in match[1].split(","):
        value = value.strip().upper().removeprefix("U+")
        if "?" in value:
            first, last = value.replace("?", "0"), value.replace("?", "F")
        else:
            first, _, last = value.partition("-")
            last = last or first
        if any(int(first, 16) <= point <= int(last, 16) for point in codepoints):
            return True
    return False


def local_fonts(text):
    """Reuse the site's exact font faces, ranges and size-adjust with local URLs."""
    source = Document((ROOT / "templates/_custom_font.html").read_text())
    # Match _custom_font.html: linked CJK faces first, inline Latin faces last.
    stylesheets = []
    for url in source.stylesheets:
        stylesheets.append((download(url).read_text(), url))
    stylesheets.append(("\n".join(source.styles), ""))
    codepoints = set(map(ord, text))
    faces = [
        (face.group(), base)
        for css, base in stylesheets
        for face in FONT_FACE.finditer(css)
        if covers_text(face.group(), codepoints)
    ]

    def localize(item):
        face, base = item
        urls = [urljoin(base, match[1]) for match in CSS_URL.findall(face)]
        if not urls:
            raise ValueError("A font face has no downloadable source")
        for index, url in enumerate(urls):
            try:
                path = download(url)
                break
            except OSError:
                if index == len(urls) - 1:
                    raise
        local_url = "../assets/" + path.name
        return re.sub(r"\bsrc\s*:[^;]+;", f"src: url('{local_url}');", face), path

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(localize, faces))
    css = "\n".join(face for face, _ in results)
    fingerprint = b"".join(hashlib.sha256(path.read_bytes()).digest() for _, path in results)
    return css, fingerprint


def text_width(text):
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in text)


def short_description(text, limit=120):
    text = " ".join(text.split())
    if text_width(text) <= limit:
        return text
    width = 0
    for index, char in enumerate(text):
        width += text_width(char)
        if width >= limit:
            prefix = text[:index]
            # Keep an English word intact when the cut falls inside it.
            if char.isascii() and char.isalnum() and prefix[-1:].isalnum():
                prefix = re.sub(r"[A-Za-z0-9]+$", "", prefix)
            return prefix.rstrip(" ,;:，。；：") + "…"
    return text


def avatar_html(config):
    avatar = config["extra"].get("avatar", "")
    if not avatar:
        return ""
    path = download(avatar) if avatar.startswith(("http://", "https://")) else ROOT / "static" / avatar.lstrip("/")
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode()
    return f'<img class="avatar" src="data:{mime};base64,{encoded}" alt="">'


def render_cover(html, font_fingerprint, takumi, destination):
    renderer_version = (ROOT / "package-lock.json").read_bytes()
    digest = hashlib.sha256(html.encode() + renderer_version + font_fingerprint).hexdigest()
    for directory in ("cards", "images"):
        (CACHE / directory).mkdir(parents=True, exist_ok=True)
    source = CACHE / "cards" / f"{digest}.html"
    image = CACHE / "images" / f"{digest}.png"
    rendered = not image.exists()
    if rendered:
        source.write_text(html)
        subprocess.run([
            str(takumi), "image", str(source), "--root", str(CACHE),
            "--width", "1200", "--height", "630", "--deny-warnings",
            "--output", str(image),
        ], check=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(image, destination)
    return rendered


def generate_site_cover(config, takumi, og_color_scheme):
    name = config["extra"].get("name", config.get("author", config["title"]))
    host = urlsplit(config["base_url"]).netloc
    description = config.get("description", "")
    bio = config["extra"].get("bio", "").strip()
    subtitle = bio or host
    description_html = f'<p class="description">{escape(description)}</p>' if description else ""
    print("Preparing blog fonts for the default OG cover…", flush=True)
    font_css, font_fingerprint = local_fonts(name + subtitle + config["title"] + description)
    site_css = "\n".join(Document((ROOT / "templates/_custom_css.html").read_text()).styles)
    template = string.Template((ROOT / "scripts/og/card.html").read_text())
    html = template.substitute(
        lang=escape(config["default_language"], quote=True),
        font_css=font_css,
        site_css=site_css,
        color_scheme=("dark " if og_color_scheme == "dark" else "") + "site-cover",
        avatar=avatar_html(config),
        name=escape(name),
        host=escape(subtitle),
        title=escape(config["title"]),
        title_size=82,
        description=description_html,
        date="",
        tags="",
    )
    destination = ROOT / "static/img/og-default.png"
    rendered = render_cover(html, font_fingerprint, takumi, destination)
    print(f'Default OG cover ready: {destination.relative_to(ROOT)} ({"rendered" if rendered else "cached"}).')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, help="Zola output directory (default: from config.toml)")
    parser.add_argument("--site", action="store_true", help="Generate static/img/og-default.png from the site identity")
    args = parser.parse_args()
    config = tomllib.loads((ROOT / "config.toml").read_text())
    og_color_scheme = config["extra"].get("og_color_scheme", "dark")
    if og_color_scheme not in ("light", "dark"):
        parser.error('extra.og_color_scheme must be "light" or "dark"')
    takumi = ROOT / "node_modules/.bin/takumi"
    if not takumi.exists():
        parser.error("Takumi is missing; run npm ci first")
    if args.site:
        generate_site_cover(config, takumi, og_color_scheme)
        return
    output = (args.output_dir or ROOT / config.get("output_dir", "public")).resolve()
    if not output.is_dir():
        parser.error(f"{output} does not exist; run zola build first")
    cards = []
    for path in sorted(output.rglob("*.html")):
        page = Document(path.read_text())
        if page.generated:
            cards.append((path, page))
    if not cards:
        print("No generated OG covers requested.")
        return

    name = config["extra"].get("name", config.get("author", config["title"]))
    host = urlsplit(config["base_url"]).netloc
    bio = config["extra"].get("bio", "").strip()
    subtitle = bio or host
    descriptions = {
        path: short_description(page.meta.get("og:description", ""))
        for path, page in cards
    }
    all_text = name + subtitle + "".join(
        page.meta["og:title"] + descriptions[path] + page.published + "".join(page.tags[:3])
        for path, page in cards
    ) + "# "
    print(f"Preparing blog fonts for {len(cards)} OG covers…", flush=True)
    font_css, font_fingerprint = local_fonts(all_text)
    site_css = "\n".join(Document((ROOT / "templates/_custom_css.html").read_text()).styles)
    template = string.Template((ROOT / "scripts/og/card.html").read_text())
    avatar = avatar_html(config)
    rendered = 0
    for path, page in cards:
        title = page.meta["og:title"]
        width = text_width(title)
        title_size = 68 if width <= 65 else 60 if width <= 95 else 52
        description = descriptions[path]
        html = template.substitute(
            lang=escape(page.lang or config["default_language"], quote=True),
            font_css=font_css,
            site_css=site_css,
            color_scheme="dark" if og_color_scheme == "dark" else "",
            avatar=avatar,
            name=escape(name),
            host=escape(subtitle),
            title=escape(title),
            title_size=title_size,
            description=f'<p class="description">{escape(description)}</p>' if description else "",
            date=escape(page.published),
            tags=escape("  ".join("#" + tag for tag in page.tags[:3])),
        )
        # Zola's own output paths handle slugs, languages and custom page paths.
        destination = path.with_name("og.png")
        rendered += render_cover(html, font_fingerprint, takumi, destination)
        print(f"  {destination.relative_to(output)}", flush=True)
    print(f"OG covers ready: {len(cards)} ({rendered} rendered, {len(cards) - rendered} cached).")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"OG generation failed: {error}")
