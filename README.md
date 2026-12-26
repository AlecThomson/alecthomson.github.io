# alecthomson.github.io

## Add a project

Add `projects/<name>.md` and push. This is a whole page:

```yaml
---
title: da-fits
summary: FITS images as dask arrays
links:
  Code: https://github.com/AlecThomson/da-fits
---
```

For a paper, its DOI is enough:

```yaml
---
paper: 10.1093/mnras/stz1438
---
```

Images, captions, order and text are optional: see `projects/_template.md`.

## Everything else

- **Papers** come from ADS every night.
- **CV**: add `static/cv.pdf` and the link appears.
- **About**: edit `about.md`.
- **Preview**: `./build.py --serve` (needs [uv](https://docs.astral.sh/uv/)).
