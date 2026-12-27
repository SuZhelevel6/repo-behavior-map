PYTHON ?= python3

.PHONY: help test install adopt check-link repair-link unlink package release

help:
	@echo "make test          运行本地回归测试"
	@echo "make install       创建指向工作树的 Codex 链接"
	@echo "make check-link    检查安装路径"
	@echo "make adopt         备份并接管与源码完全一致的普通安装目录"
	@echo "make repair-link   修复已经失效的目录链接"
	@echo "make unlink        仅移除本仓库对应的安装链接"
	@echo "make package       从本地版本标签构建 ZIP"
	@echo "make release       测试通过后再生成本地安装包"

test:
	$(PYTHON) -B -m unittest discover -s tests -p 'test_*.py' -v

install:
	$(PYTHON) -B tools/install.py

adopt:
	$(PYTHON) -B tools/install.py --adopt

check-link:
	$(PYTHON) -B tools/install.py --check

repair-link:
	$(PYTHON) -B tools/install.py --repair

unlink:
	$(PYTHON) -B tools/install.py --unlink

package:
	$(PYTHON) -B tools/release.py

release: test
	$(PYTHON) -B tools/release.py
