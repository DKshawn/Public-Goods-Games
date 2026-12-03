# 只读核对与设计记录

2026-12-03。两个参考项目在 /tmp 独立只读查看；新仓库从空目录编写，未复制源码、名单、密钥或既有数据。

- [Exp-all-in-one 教师首页](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/teacher/page.tsx) 使用受限的教师入口与独立创建表单。本项目采用 /teacher 创建、重入和控制。
- [房间入口](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/room/%5Bcode%5D/page.tsx) 按房间与角色选择学生／教师视图。[教师命令](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/api/rooms/%5Bcode%5D/commands/route.ts) 向服务传递房间、凭据、会话和命令。这里在后端验证教员密钥、席位密钥、房间、阶段和轮次。
- [Demo 入口](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/demo/page.tsx) 独立路由。这里开放独立标识的合成 Demo，自建 29 个机器人；数据文件与多人房间隔离。
- [ProbWeightingApp 日语首页](https://github.com/DKshawn/ProbWeightingApp/blob/ede166c4ee97443bfd1788318db1cd46e506f0f9/frontend/public/pwf/app.js) 记录说明版本、主动选择和接受时间，恢复时检查同意。这里同意前不创建席位，拒绝纯本地退出；无人口学字段。
- Library 的 Public_Goods_150_Expanded_Research_Proposal.pdf 已读取第5–9页文本。p5 H1 双侧、新规零；p6 公式、策略表、反馈；p7 组层分配、双向替换、岛、不可执行；p8 时间线、记录、可选信念；p9 留组者、ITT、示例阈值与干扰。六组岛与保护席位均为原型决定。未将独立岛数或 3600 行解释为独立观测数量。

## 界面改版的视觉依据

在 1280×900 Chromium 视口打开参考站首页 https://exp-all-in-one.vercel.app/ ，并与相同视口的本项目前后版本核对。参考首页采用浅灰底、白色入室卡、左侧大标题、紫色整宽主要操作。参考 /teacher 与 /demo 实际跳到教师登录页；无有效房间码及授权凭据，未进入线上学生房间或控制台。未在参考站提交数据。

以下文件在同一只读参考提交 4740e9e 核对：

- src/app/globals.css、src/app/page.tsx：底色 #f6f7fb、主强调色 #5456c7、Demo 黄 #f4cb51、首页两栏间隔和可见焦点。新版沿用卡片、分栏、主次按钮层级，采用独立的海军蓝与金色点数视觉。
- src/components/teacher-hub.tsx、src/experiments/double-auction/components/room.tsx：返回链接有次按钮外观；房间含轮次、阶段、连接／加载和命令禁用状态。新版对参与、准备、提交分别计数；暂停、关轮和欠测关轮有不同层级。
- src/experiments/double-auction/components/demo-entry.tsx：Demo 标记、准备中反馈、独立配置入口。新版沿用已有合成数据隔离，固定黄色模式标记，点击操作即时显示处理状态。
