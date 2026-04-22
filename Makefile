.PHONY: help install run dry-run qa clean doctor

COURSE ?= ESE650

help:
	@echo "用法："
	@echo "  make install              - 安装 Python 依赖"
	@echo "  make doctor               - 检查 tectonic / pandoc / 字体是否就绪"
	@echo "  make dry-run COURSE=X     - 只估 token，不花钱"
	@echo "  make run COURSE=X         - 跑完整 pipeline"
	@echo "  make qa COURSE=X          - 只跑 QA（PDF 已存在时）"
	@echo "  make clean                - 清 cache/ 和 outputs/"

install:
	pip install -e .

doctor:
	@python -m scripts.cli doctor

dry-run:
	@python -m scripts.cli run --course $(COURSE) --dry-run

run:
	@python -m scripts.cli run --course $(COURSE)

qa:
	@python -m scripts.cli qa --course $(COURSE)

clean:
	rm -rf cache/* outputs/*
	touch cache/.gitkeep outputs/.gitkeep
	@echo "cache/ 和 outputs/ 已清空"
