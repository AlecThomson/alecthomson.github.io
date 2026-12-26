#!/usr/bin/env python3
"""Add a project from a link.

    ./add.py https://github.com/AlecThomson/da-fits
    ./add.py 10.1093/mnras/stz1438
    ./add.py https://arxiv.org/abs/1905.09285

A GitHub link takes its title, summary and docs link from the repository. A
paper must already be in publications.bib. Edit the new file to say more.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50].strip("-")


def get_repo(name: str) -> dict:
    request = urllib.request.Request(f"https://api.github.com/repos/{name}")
    if token := os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            sys.exit(f"GitHub has no public repository {name}")
        sys.exit(f"GitHub refused the lookup of {name} ({error.code}). Try again later")


def from_repo(name: str) -> tuple[str, dict]:
    repo = get_repo(name)
    links = {"Code": repo["html_url"]}
    if homepage := (repo.get("homepage") or "").strip():
        links["Docs"] = homepage if "://" in homepage else f"https://{homepage}"
    return slugify(repo["name"]), {
        "title": repo["name"],
        "summary": (repo.get("description") or "").strip().rstrip("."),
        "links": links,
    }


def from_paper(field: str, value: str) -> tuple[str, dict]:
    for entry in re.split(r"\n(?=@)", (ROOT / "publications.bib").read_text()):
        found = re.search(rf"^\s*{field} = \{{(.*?)\}}", entry, re.M)
        if found and found[1].lower() == value.lower():
            doi = re.search(r"^\s*doi = \{(.*?)\}", entry, re.M)
            title = re.search(r'^\s*title = "?\{(.*?)\}"?,?$', entry, re.M)
            if doi and title:
                return slugify(title[1].split(":")[0]), {"paper": doi[1]}
    sys.exit(f"{value} is not in publications.bib yet. Is it linked to your ORCID?")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("link", help="GitHub link, DOI or arXiv link")
    parser.add_argument("--title", default="", help="use this title instead")
    parser.add_argument("--summary", default="", help="use this summary instead")
    args = parser.parse_args()

    link = args.link.strip()
    if match := re.search(r"github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?(?:[/?#]|$)", link):
        slug, page = from_repo(match[1])
    elif match := re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", link):
        slug, page = from_paper("eprint", match[1])
    elif match := re.search(r"\b10\.\d{4,}/\S+", link):
        slug, page = from_paper("doi", match[0])
    else:
        sys.exit("That isn't a GitHub link, DOI or arXiv link")

    page |= {key: value for key in ("title", "summary") if (value := getattr(args, key).strip())}
    path = ROOT / "projects" / f"{slug}.md"
    if path.exists():
        sys.exit(f"projects/{path.name} already exists")

    # JSON strings are valid YAML, so any title or summary is safe here.
    lines = []
    for key, value in page.items():
        if isinstance(value, dict):
            lines += [f"{key}:", *(f"  {name}: {json.dumps(url)}" for name, url in value.items())]
        else:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
    path.write_text("\n".join(["---", *lines, "---", ""]))
    print(f"Added projects/{path.name}")


if __name__ == "__main__":
    main()
