#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jinja2>=3.1", "markdown>=3.6", "pillow>=11", "pylatexenc>=2.10,<3", "pyyaml>=6"]
# ///
"""Build the site into _site/.

    ./build.py           build once
    ./build.py --serve   build, then serve at http://localhost:8000

Papers come from publications.bib.
The CV button appears once static/cv.pdf exists.
"""

import functools
import http.server
import re
import shutil
import sys
from pathlib import Path

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from PIL import Image
from pylatexenc.latex2text import LatexNodes2Text

ROOT = Path(__file__).parent
OUT = ROOT / "_site"
SITE_URL = "https://alecthomson.github.io/"
ME = "Thomson"
PHOTO_WIDTH = 480
NAV = {"About": "about.html", "Papers": "papers.html"}

JOURNALS = {
    r"\aap": "A&A",
    r"\aj": "AJ",
    r"\apj": "ApJ",
    r"\apjl": "ApJL",
    r"\apjs": "ApJS",
    r"\mnras": "MNRAS",
    r"\nat": "Nature",
    r"\pasa": "PASA",
    r"\pasp": "PASP",
}
latex = LatexNodes2Text(math_mode="text", strict_latex_spaces=False)


# --- Papers -----------------------------------------------------------------


def clean(value: str) -> str:
    """LaTeX to plain text. ADS writes en dashes as a box-drawing character."""
    text = latex.latex_to_text(value).replace("─", "–").replace("\N{TILDE OPERATOR}", "~")
    return re.sub(r"\s+", " ", text).strip()


def parse_bib(text: str) -> list[dict]:
    """Read the regular, one-field-per-line bibtex that ADS exports."""
    entries = []
    for raw in re.split(r"\n(?=@)", text.strip()):
        kind, body = re.match(r"@(\w+)\{[^,]+,\s*(.*)\}\s*$", raw, re.S).groups()
        entry = {"kind": kind.lower()}
        for field in re.split(r",\s*\n\s*(?=\w+\s*=\s)", body.strip().rstrip(",")):
            name, value = field.split("=", 1)
            entry[name.strip().lower()] = value.strip().strip('"')
        entries.append(entry)
    return entries


def byline(authors: str) -> str:
    surnames = [clean(a).split(",")[0] for a in re.split(r"\s+and\s+", authors)]
    if len(surnames) > 2:
        return f"{surnames[0]} et al."
    return " & ".join(surnames)


def venue(entry: dict) -> str:
    if entry["kind"] == "phdthesis":
        return f"PhD thesis, {clean(entry['school'])}"
    journal = entry.get("journal", "")
    if "arxiv" in journal.lower():
        return "arXiv preprint"
    name = JOURNALS.get(journal.strip("{}"), clean(journal))
    if not name:
        return clean(entry.get("publisher", entry.get("howpublished", "")))
    volume = clean(entry.get("volume", ""))
    page = clean(entry.get("eid", entry.get("pages", ""))).split("-")[0].split("–")[0]
    return ", ".join(filter(None, [f"{name} {volume}".strip(), page]))


def load_papers() -> tuple[list[dict], list[dict]]:
    """Return (papers, datasets), newest first, with corrections folded in."""
    papers, datasets, corrections = [], [], []
    for entry in parse_bib((ROOT / "publications.bib").read_text()):
        doi = clean(entry["doi"]) if "doi" in entry else None
        arxiv = entry["eprint"].strip("{}") if "eprint" in entry else None
        item = {
            "title": clean(entry["title"]),
            "by": byline(entry["author"]),
            "venue": venue(entry),
            "year": int(entry["year"]),
            "doi": doi,
            "arxiv": arxiv,
            "url": f"https://doi.org/{doi}" if doi else entry["adsurl"].strip("{}"),
            "correction": None,
        }
        item["mine"] = item["by"].startswith(ME)
        if entry["kind"] in ("dataset", "software"):
            datasets.append(item)
        elif re.search(r"erratum|corrigendum", item["title"], re.I):
            corrections.append(item)
        else:
            papers.append(item)

    def key(title: str) -> str:
        title = re.sub(r"^erratum\W*", "", title, flags=re.I)
        return re.sub(r"\W", "", title).lower()[:60]

    by_title = {key(p["title"]): p for p in papers}
    for item in corrections:
        parent = by_title.get(key(item["title"]))
        if parent:
            parent["correction"] = item["url"]
        else:
            papers.append(item)

    papers.sort(key=lambda p: p["year"], reverse=True)
    datasets.sort(key=lambda p: p["year"], reverse=True)
    return papers, datasets


# --- Pages ------------------------------------------------------------------


def load_about() -> dict:
    """Read about.md, and shrink its photo to WebP."""
    _, front, body = (ROOT / "about.md").read_text().split("---", 2)
    with Image.open(ROOT / yaml.safe_load(front)["image"]) as image:
        image.thumbnail((PHOTO_WIDTH, image.height), Image.Resampling.LANCZOS)
        image.convert("RGB").save(OUT / "about.webp", quality=75, method=6)
        size = image.size
    return {"width": size[0], "height": size[1], "body": markdown.markdown(body, extensions=["tables", "smarty"])}


def build() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    shutil.copytree(ROOT / "static", OUT / "static")
    shutil.copy(ROOT / "publications.bib", OUT)

    papers, datasets = load_papers()

    site = {
        "site_url": SITE_URL,
        "nav": NAV,
        "cv": (ROOT / "static/cv.pdf").exists(),
        "contact": yaml.safe_load((ROOT / "contact.yaml").read_text()),
    }
    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True,
    )  # fmt: skip

    def page(path: str, template: str, **context) -> None:
        html = env.get_template(template).render(path=path, **site, **context)
        (OUT / path).write_text(html)

    page("index.html", "home.html")
    page("about.html", "about.html", about=load_about())
    page("contact.html", "contact.html")
    page("papers.html", "papers.html", papers=papers, datasets=datasets)
    print(f"Built {len(papers)} papers, {len(datasets)} datasets into {OUT.name}/")


if __name__ == "__main__":
    build()
    if "--serve" in sys.argv:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=OUT)
        print("http://localhost:8000")
        http.server.ThreadingHTTPServer(("localhost", 8000), handler).serve_forever()
