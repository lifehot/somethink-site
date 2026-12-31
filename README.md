# 有点东西 Somethink

聚焦消费与生活世界的每日商业洞察，关注中国消费创新、全球品牌、零售与创意广告。

## 自动发布

创刊号（Issue #1）发布前，首页只展示刊物介绍和上线预告。从创刊号起，按东八区（UTC+8）日期发布，只收录正式刊期。

- `index.html` 展示最新一期。
- `editions/YYYY-MM-DD.html` 保存当日归档。
- `editions/manifest.json` 索引所有已发布的刊期。

## 手动编辑

1. 在 GitHub 打开 `main` 分支的 `index.html`，点击铅笔编辑。修改介绍时，请同步更新 `description` 和 `og:description`。
2. 点击 **Commit changes**，填写修改说明，选择新建分支并发起拉取请求（PR）。本地编辑时，在仓库根目录运行 `python3 scripts/verify-site.py`。
3. 在 PR 中查看 **Verify site** 检查结果。合并到 `main` 后，GitHub Pages 会自动发布。可在 **Actions** 查看部署进度，成功后刷新 [somethink.space](https://somethink.space/) 查看。

仓库和提交历史均公开。请勿上传密钥、客户资料、内部文档或试刊内容。请保留域名配置 `CNAME` 和空文件 `.nojekyll`。
