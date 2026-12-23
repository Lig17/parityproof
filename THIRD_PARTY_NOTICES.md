# Third-party notices

ParityProof is MIT licensed. It installs these packages; none of their source is copied into this repository. Licences were read from the installed packages.

| Used by the app | Licence |
|---|---|
| FastAPI, Pydantic, Z3 | MIT |
| Starlette, Uvicorn, httpx2, NumPy, pandas | BSD-3-Clause (NumPy bundles parts under other permissive licences) |
| python-multipart, Anthropic SDK, Apache ECharts | Apache-2.0 |
| Pillow | MIT-CMU |
| React, React DOM, Tailwind CSS | MIT |

| Used only for building and testing | Licence |
|---|---|
| pytest, Ruff, Vite, Vitest, jsdom, oxlint, Testing Library | MIT |
| SciPy (with the HiGHS solver, MIT) | BSD-3-Clause |
| TypeScript, Playwright | Apache-2.0 |
| @axe-core/playwright | MPL-2.0 |

Apache ECharts is a product of the Apache Software Foundation. The built app includes ECharts, React and Tailwind output.

**Data.** [VisText](https://vis.csail.mit.edu/pubs/vistext/) (Tang, Boggust and Satyanarayan, ACL 2023) is GPL-3.0. A script downloads it to an ignored folder. This repository holds caption IDs, our own annotations by category position, and scores. It holds no VisText captions, images or data tables.

**Model.** The local tests used Qwen3.5 4B through Ollama. Neither is included.
