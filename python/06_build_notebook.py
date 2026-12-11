"""
06_build_notebook.py
Phase 4 - Builds notebooks/01_EDA.ipynb from python/04_eda.py and runs it,
so the notebook (for presentation) and the script (for automation) never drift apart.

Cells are split on "# %%" lines; "# %% [markdown]" cells become text cells.
Run from the project root:   python python/06_build_notebook.py
"""
from pathlib import Path

import nbformat
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parent.parent
source = (ROOT / "python/04_eda.py").read_text(encoding="utf-8")
body = source[source.index("\n# %%"):]                    # skip the module docstring

cells = []
for chunk in body.split("\n# %%")[1:]:
    header, _, content = chunk.partition("\n")
    if header.strip() == "[markdown]":
        text = "\n".join(line[2:] if line.startswith("# ") else line.lstrip("#") for line in content.strip().splitlines())
        cells.append(nbformat.v4.new_markdown_cell(text))
    else:
        cells.append(nbformat.v4.new_code_cell(content.strip()))

nb = nbformat.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"name": "expense-tracker", "display_name": "Python (expense-tracker)", "language": "python"}})
ExecutePreprocessor(timeout=300, kernel_name="expense-tracker").preprocess(
    nb, {"metadata": {"path": str(ROOT / "notebooks")}})       # run it, keeping outputs and charts
out = ROOT / "notebooks/01_EDA.ipynb"
nbformat.write(nb, out)
print(f"Notebook written and executed: {out} ({len(cells)} cells)")
