# Notebooks

Exploratory work uses the same reusable modules as the CLI, so results stay reproducible:

```python
from macro_lab.store import Store
from macro_lab.research import studies, tools, framework

with Store(read_only=True) as st:
    r = studies.study_inflation_persistence(st)  # StudyResult: findings, tables, sensitivity, limitations
    print(framework.render(r, str(st.data_as_of())))
    core = tools.frame(st, "PCE_CORE")  # transformed latest-vintage frame
    vint = __import__(
        "macro_lab.vintages", fromlist=["x"]
    )  # release vintages (BEA archive), see docs/vintages.md
```

Rules: open the store read-only; never write synthetic data to `data/`; persist results only through
`framework.persist` (timestamped, never overwritten). Run Jupyter with `uv run --with jupyter jupyter lab`
(not a project dependency).
