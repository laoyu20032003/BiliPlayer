import sys, pathlib
REPO = pathlib.Path(r"D:\GitHub\BiliPlayer")
sys.path.insert(0, str(REPO / "BiliManager"))
from bilimgr.document import LibraryDocument  # noqa: E402

p = REPO / "libraries" / "chinesecalligraphy" / "config.json"
doc = LibraryDocument.load(p)
issues = doc.validate()
print("问题数:", len(issues))
for it in issues[:20]:
    print(" -", it)
