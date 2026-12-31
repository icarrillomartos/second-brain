"""Check local documentation references without fetching external pages.

Scope: README.md and docs/. docs/evidence/ is excluded: it is a dated record of
past test runs whose links point to the documentation of that date (Git keeps it).
"""
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
evidence = root / "docs" / "evidence"
problems = []
count = 0
pages = [*root.glob("*.md"), *root.joinpath("docs").rglob("*.md")]
for page in [p for p in pages if evidence not in p.parents]:
    content = page.read_text(encoding="utf-8")
    links = re.findall(r"\[[^\]]*\]\(([^)]+)\)", content)
    links += re.findall(r'''(?:src|href)=["']([^"']+)["']''', content)
    for link in links:
        target = link.strip("<>").split("#", 1)[0]
        if not target or re.match(r"[a-z]+:", target):
            continue
        count += 1
        path = (page.parent / target).resolve()
        if not path.exists() or root not in path.parents and path != root:
            problems.append({"page": str(page.relative_to(root)), "target": target})
print(json.dumps({"local_links_checked": count, "problems": problems}, ensure_ascii=False, indent=2))
raise SystemExit(1 if problems else 0)
