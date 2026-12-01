"""讓測試找得到 skill 的 scripts/ 與專案根目錄的 document_closure/。

在專案根目錄跑:  py -m pytest .claude/skills/nss-publish-gate/tests -q
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.path.insert(0, os.getcwd())
