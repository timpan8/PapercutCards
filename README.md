# PaperCut Card Import Builder

Desktop-GUI i Python (PySide6) för att läsa:
- PaperCut user export (CSV)
- Kortlista (CSV/XLSX)

och generera en PaperCut user import CSV med kortnummer (decimal + base64 av textsträngen).

## Körning

```bash
python3 -m pip install PySide6 pandas openpyxl pytest
python3 papercut_gui_tool.py
```

## Test

```bash
pytest -q
```
