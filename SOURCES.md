# 只读核对与设计记录

2026-12-03。两个参考项目在 /tmp 独立只读查看；新仓库从空目录编写，未复制源码、名单、密钥或既有数据。

- [Exp-all-in-one 教师首页](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/teacher/page.tsx) 使用受限的教师入口与独立创建表单。本项目采用 /teacher 创建、重入和控制。
- [房间入口](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/room/%5Bcode%5D/page.tsx) 按房间与角色选择学生／教师视图。[教师命令](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/api/rooms/%5Bcode%5D/commands/route.ts) 向服务传递房间、凭据、会话和命令。这里在后端验证教员密钥、席位密钥、房间、阶段和轮次。
- [Demo 入口](https://github.com/DKshawn/Exp-all-in-one/blob/4740e9ef2c50985c458b2ccbcd187906bd2a765e/src/app/demo/page.tsx) 独立路由。这里开放独立标识的合成 Demo，自建 29 个机器人；数据文件与多人房间隔离。
- [ProbWeightingApp 日语首页](https://github.com/DKshawn/ProbWeightingApp/blob/ede166c4ee97443bfd1788318db1cd46e506f0f9/frontend/public/pwf/app.js) 记录说明版本、主动选择和接受时间，恢复时检查同意。这里同意前不创建席位，拒绝纯本地退出；无人口学字段。
- Library 的 Public_Goods_150_Expanded_Research_Proposal.pdf 已读取第5–9页文本。p5 H1 双侧、新规零；p6 公式、策略表、反馈；p7 组层分配、双向替换、岛、不可执行；p8 时间线、记录、可选信念；p9 留组者、ITT、示例阈值与干扰。六组岛与保护席位均为原型决定。未将独立岛数或 3600 行解释为独立观测数量。
