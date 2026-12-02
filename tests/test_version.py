import re

import codereview


def test_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+", codereview.__version__)      # 版本號的唯一來源;發版步驟見 docs/RELEASING.md
