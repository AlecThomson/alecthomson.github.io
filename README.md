# alecthomson.github.io

## Add a project

**Paste a link.** Open [Site → Run workflow](https://github.com/AlecThomson/alecthomson.github.io/actions/workflows/site.yml),
paste a GitHub link, DOI or arXiv link, and run it. The page is live when the run finishes.

**Or from a terminal:** `./add.py https://github.com/AlecThomson/da-fits`, then commit and push.

Either way you get a small file in `projects/`, which you can edit on GitHub to say more:

```yaml
---
title: da-fits
summary: FITS images as dask arrays
links:
  Code: https://github.com/AlecThomson/da-fits
---
```

Images, captions, order and text are optional: see `projects/_template.md`.

## Everything else

- **Papers** update every night from ADS (now SciX). A paper appears once it is linked to my ORCID.
- **CVs**: upload `cv.pdf` and `astro-cv.pdf` to `static/`. Each button appears once its file is there.
- **Contact**: edit `contact.yaml`.
- **About**: edit `about.md`.
- **Preview**: `./build.py --serve` (needs [uv](https://docs.astral.sh/uv/)).
