---
title: da-fits
summary: FITS images as dask arrays, read and written in parallel without pulling the whole file into memory
links:
  Code: https://github.com/AlecThomson/da-fits
  Docs: https://da-fits.readthedocs.io
order: 2
---

Works under any dask scheduler, including `dask.distributed`, where astropy's
own writer [silently writes zeros](https://github.com/astropy/astropy/issues/11159).

```python
import dafits

with dafits.open("cube.fits") as hdul:
    cube = hdul[0].data  # dask array, nothing read yet
    header = hdul[0].header

spectrum = cube[:, 512, 512].compute()  # reads one value per plane
dafits.writeto("scaled.fits", cube * 2, header)
```
