# 代码与数据管理规范

## 1. 每次任务结束流程

每次代码修改、部署或数据处理结束前执行：

1. 在 `docs/worklogs/` 新建或更新本次 Markdown 工作日志。
2. 更新 `CHANGELOG.md`，记录代码、配置和部署变化。
3. 更新 `TASKS.md`，维护进行中、待办和已完成任务。
4. 执行必要的语法检查、测试或数据质量检查。
5. 查看 `git diff`，确认不包含密码、SSH 凭据、临时文件或大体积原始数据。
6. 创建内容明确的 Git 提交。
7. 配置远端后，将提交推送到远端仓库。

## 2. 代码管理

以下内容进入普通 Git：

- Python、Shell 和配置代码；
- README、工作日志和任务记录；
- 不含秘密信息的模型配置、数据集配置；
- 标定结果的脱敏摘要和评估报告；
- 小体积测试样例。

以下内容不得提交：

- 密码、访问令牌和私钥；
- 本地 SSH `known_hosts` 文件；
- Python 缓存、运行日志和 PID 文件；
- 临时下载或远端代码副本。

## 3. 数据管理

相机原始图片和视频通常不适合直接存入普通 Git 历史：

- 原始标定图片、训练图片和视频：推荐 Git LFS、DVC 或独立对象存储；
- 普通 Git 只记录数据清单、哈希、采集参数、标签版本和存储位置；
- 模型权重建议使用 Git LFS 或模型制品仓库；
- 标定结果 JSON 在确认有效后可进入 Git，但应同时记录输入图片清单和代码提交号。

建议的数据目录结构：

```text
data/
  raw/             # 原始图片/视频，不直接进入普通 Git
  manifests/       # 数据清单、哈希和划分文件，进入 Git
  annotations/     # 标注文件，进入 Git或DVC
  processed/       # 处理后数据，通常由 DVC 管理
artifacts/
  calibration/     # 有效标定结果及报告
  models/          # 模型权重，使用 Git LFS/制品仓库
```

## 4. 提交信息建议

```text
feat(calibration): add dual-axis capture gate
fix(calibration): save the frame associated with detected corners
docs(worklog): record Orange Pi calibration deployment
data(manifest): register calibration image batch
```
