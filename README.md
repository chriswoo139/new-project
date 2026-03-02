# Coupang 差评总结脚本

这是一个 Python 脚本，用于抓取 Coupang 商品低分评论（默认 1-2 星）并自动输出中文总结。

## 安装

```bash
python -m venv .venv
source .venv/bin/activate
pip install requests beautifulsoup4
```

## 使用

```bash
python coupang_negative_review_summary.py \
  --url "https://www.coupang.com/vp/products/123456789" \
  --pages 5 \
  --size 10 \
  --output summary.md
```

参数说明：

- `--url`：商品链接（必填）
- `--pages`：抓取评论页数，默认 `3`
- `--size`：每页评论条数，默认 `10`
- `--delay`：每页之间的基础延迟秒数，默认 `1.2`
- `--output`：输出 markdown 文件名，默认 `coupang_negative_summary.md`

## 输出示例

生成的 markdown 包含：

- 差评数量
- 高频负面关键词
- 代表性差评示例

## 注意事项

- 网站结构随时可能变动，若抓取不到内容，可调整 `parse_reviews` 的 CSS 选择器。
- 请遵守目标网站使用条款与当地法律法规，合理控制请求频率。
