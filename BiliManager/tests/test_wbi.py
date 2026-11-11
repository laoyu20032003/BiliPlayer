from __future__ import annotations

import json
from pathlib import Path

from bilimgr.bili.wbi import mixin_key, sign

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_wbi_vectors() -> None:
    payload = json.loads(
        (REPO_ROOT / "shared" / "contract" / "wbi-vectors.json").read_text(encoding="utf-8")
    )
    algorithm = payload["algorithm"]
    img_key = algorithm["imgKey"]
    sub_key = algorithm["subKey"]

    assert mixin_key(img_key, sub_key) == algorithm["expectedMixinKey"]

    for vector in payload["vectors"]:
        signed = sign(
            vector["params"],
            img_key=img_key,
            sub_key=sub_key,
            wts=vector["wts"],
        )
        assert signed.query == vector["expectedQuery"], vector["name"]
        assert signed.w_rid == vector["expectedWRid"], vector["name"]
