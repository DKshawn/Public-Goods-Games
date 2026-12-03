# 公共財実験室 · 公共财博弈研究原型

Python 3.10+ 标准库、SQLite、原生 HTML/JS。服务无需联网。正式研究默认锁定，预览使用合成数据。

## 启动与演示

解压归档，在本目录执行 `python server.py`，在同一电脑访问 http://127.0.0.1:3000/。通过 `PORT` 改端口，`PG_DATA` 改私有数据目录。默认绑定回环。Cloud 授权预览使用 `PG_BIND=0.0.0.0 PORT=3000 python server.py`。

1. 快速体验：打开 /demo，阅读日语说明、同意、完成练习（答案 20、28）和事前选择，按「デモを進める」。选任意投入、确认、推进看结算，再进下一轮。独立数据库 demo.sqlite，30 个合成席位，其中 29 个机器人。
2. 多人：教师打开 /teacher，在项目目录运行 `cat private/host-key` 获取本次启动随机密钥。也可启动前自行设置 PG_HOST_KEY。选择模擬、规模、轮数、事前测量、分层窗口与处理方案。保存房间码和各席的一次性券；同一教师可按房间码重入。模拟房间和正式房间使用独立数据库。
3. 每个合成学生用独立浏览器上下文访问 /，同意并输入房间码和专属券，完成理解题和启用的事前项目。各席完成准备方可开始。录入页不会预选投入；确定后不可改写。刷新同一标签可续接，关闭标签可能丢失该匿名席位的凭据。
4. 教师按开始、暂停／恢复、截止并公布结果、下一轮。缺答需明确选择欠測截止。第9轮仅一次交换。页面每约1.8秒刷新状态。实验中退出不会替换席位；开场前退出可另建模拟房间。教师导出仅含匿名研究数据的 JSON。
5. 自动完整演示：`python verify.py`。测试使用临时目录和临时端口，跨 150 个独立席位运行 24 轮，不会改动预览。浏览器部分需要 Python playwright 包及 Chromium（可用 CHROMIUM 指定可执行文件）。在新环境安装浏览器测试依赖：`python -m pip install playwright`，并安装系统 Chromium。运行应用本身不需这些依赖。

## 数据与复核

- `config` 包含模式、规模、设置和随机种子；`participants` 以匿名 id 联结理解题、事前项目、初末组与保护席；`allocation` 记录岛、原组 X/Y、匹配排序量、资格池、移动和回退原因；`rounds` 保存每人每轮组、角色、实际移动、同伴、反馈、反应时和有效／缺答／退出。成员记录 arm/role 指原组被分配的角色，去向按 group 与 allocation 联结。单轮明细在关轮时冻结。导出不含参加券或会话凭据。
- `python analyze.py 导出.json` 输出 H1 暂定描述性模板。详细参数和数据缺失解释见 SETTINGS.md。SOURCES.md 记录参考依据，TESTING.md 记录实际测试。
- 数据库和随机主持密钥保存在 private/，不进入源码包。服务端串行事务保证提交、截止及交换一致。当前主持密钥适用于实例内各房间，适合单主持研究原型；未实现多教师机构账户。正式启用需要由环境管理员人工提供 private/approval.json，其中 approved 为 true，responsible、ethics、payment、contact、retention、withdrawal 均为已审批日语文本。当前交付没有该文件。启用前需另行审定日语说明、支付与统计方案。没有邮件、名单上传或支付接口。

## 构建

`python -m py_compile game.py server.py analyze.py verify.py` 和 `node --check app.js` 检查代码。静态资源由同一服务提供，无前端打包依赖。在独立仓库中使用 `git archive --format=zip --prefix=public-goods-150/ -o ../public-goods-150.zip HEAD` 生成仅含版本化源码的归档。
