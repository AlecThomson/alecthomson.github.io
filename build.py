#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jinja2>=3.1", "markdown>=3.6", "pillow>=11", "pylatexenc>=2.10,<3", "pyyaml>=6"]
# ///
"""Build the site into _site/.

    ./build.py           build once
    ./build.py --serve   build, then serve at http://localhost:8000

Every projects/*.md file becomes a page. Papers come from publications.bib.
The CV buttons appear once static/cv.pdf and static/astro-cv.pdf exist.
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
IMAGE_WIDTHS = (400, 800, 1600)
NAV = {"About": "about.html", "Projects": "projects.html", "Papers": "papers.html"}
CVS = {"CV": "static/cv.pdf", "Astro CV": "static/astro-cv.pdf"}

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
            "project": None,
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


# --- Projects ---------------------------------------------------------------


def web_image(source: Path) -> dict:
    """Shrink a local image to WebP at the sizes the page needs."""
    folder = OUT / source.parent.relative_to(ROOT)
    with Image.open(source) as image:
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        widths = sorted({min(w, image.width) for w in IMAGE_WIDTHS})
        files = []
        for width in widths:
            height = round(image.height * width / image.width)
            target = folder / f"{source.stem}-{width}.webp"
            image.resize((width, height), Image.Resampling.LANCZOS).save(target, quality=75, method=6)
            files.append((target.name, width))
    return {
        "src": files[-1][0],
        "srcset": ", ".join(f"{f} {w}w" for f, w in files),
        "width": width,
        "height": height,
    }


def load_page(path: Path) -> dict:
    """Read a Markdown file with a YAML header, and shrink its images."""
    _, front, body = path.read_text().split("---", 2)
    page = {"image": None, **(yaml.safe_load(front) or {})}
    if page["image"]:
        page["image"] = web_image(path.parent / page["image"])
    html = markdown.markdown(body, extensions=["fenced_code", "tables", "smarty"])
    page["body"] = re.sub(
        r'src="(?!https?:)([^"]+)"',
        lambda m: 'loading="lazy" src="{src}" srcset="{srcset}" sizes="(min-width: 44rem) 41rem, 92vw" '
        'width="{width}" height="{height}"'.format(**web_image(path.parent / m[1])),
        html,
    )
    return page


def load_project(path: Path, papers: list[dict]) -> dict:
    project = {
        "title": None, "summary": "", "alt": "", "caption": "", "links": {}, "paper": None, "order": 100,
        **load_page(path),
        "slug": path.stem,
    }  # fmt: skip

    if project["paper"]:
        paper = next((p for p in papers if p["doi"] == project["paper"]), None)
        if paper is None:
            sys.exit(f"{path.name}: no paper with DOI {project['paper']} in publications.bib")
        paper["project"] = project["slug"]
        project["paper"] = paper
        project["title"] = project["title"] or paper["title"]
        links = {"Paper": paper["url"]}
        if paper["arxiv"]:
            links["arXiv"] = f"https://arxiv.org/abs/{paper['arxiv']}"
        project["links"] = links | project["links"]

    if not project["title"]:
        sys.exit(f"{path.name}: needs a title, or a paper to take it from")
    return project


# --- Pages ------------------------------------------------------------------


def build() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / "projects").mkdir(parents=True)
    shutil.copytree(ROOT / "static", OUT / "static")
    shutil.copy(ROOT / "publications.bib", OUT)

    papers, datasets = load_papers()
    files = [f for f in (ROOT / "projects").glob("*.md") if not f.name.startswith("_")]
    projects = sorted((load_project(f, papers) for f in files), key=lambda p: (p["order"], p["title"].lower()))

    site = {
        "site_url": SITE_URL,
        "nav": NAV,
        "cvs": {name: url for name, url in CVS.items() if (ROOT / url).exists()},
        "contact": yaml.safe_load((ROOT / "contact.yaml").read_text()),
    }
    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True,
    )  # fmt: skip

    def page(path: str, template: str, **context) -> None:
        root = "../" * path.count("/")
        html = env.get_template(template).render(root=root, path=path, **site, **context)
        (OUT / path).write_text(html)

    page("index.html", "home.html")
    page("about.html", "about.html", about=load_page(ROOT / "about.md"))
    page("contact.html", "contact.html")
    page("papers.html", "papers.html", papers=papers, datasets=datasets)
    page("projects.html", "projects.html", projects=projects)
    for project in projects:
        page(f"projects/{project['slug']}.html", "project.html", project=project)
    print(f"Built {len(projects)} projects, {len(papers)} papers, {len(datasets)} datasets into {OUT.name}/")


if __name__ == "__main__":
    build()
    if "--serve" in sys.argv:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=OUT)
        print("http://localhost:8000")
        http.server.ThreadingHTTPServer(("localhost", 8000), handler).serve_forever()
