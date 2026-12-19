# 第 27 题 · 物料清单和报价自动核算

本机运行，使用自拟示例。请勿把真实历史报价、客户资料或运行数据提交到仓库。

在项目根目录使用 Python 3.12 安装依赖并启动。

    python -m pip install -r backend/requirements.txt
    python run.py

打开 http://127.0.0.1:18727/order/27 。导入正确基准版和含五处错漏的演练版，分别检查核算结果和逐项差异。后端位于 backend，前端源码位于 source/frontend，ui 为预构建界面。重建时在 source/frontend 运行 npm ci 和 npm run build，将 dist 内容复制到 ui 后重新启动。
