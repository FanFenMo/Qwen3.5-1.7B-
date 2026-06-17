# 紧凑详情窗 UI 与登录线条优化记录

## 目标

根据最新界面反馈，角色卡、资料采集、微调训练等页面不再直接铺开大段详细表单，而是只显示可点击的小标题。用户点击小标题后，在当前主窗口上弹出附着式详情小窗，查看并修改对应内容。登录界面补充更丰富的流动线条和节点动画，让视觉更顺滑。

## 执行内容

1. 新增 `DetailPopup`，作为贴在主窗口内的详情小窗，支持单行、多行、只读输出和保存回写。
2. 新增统一的详情入口按钮样式，角色卡页改为九个小标题入口：角色名称、人设、语气、安全边界、工具策略、专长知识包、推理预设 JSON、QLoRA Adapter 路径、UI 图标路径。
3. 资料采集页改为五个小标题入口：角色关键词 / 新角色名、角色数据需求、资料 URL、最终训练 JSONL、运行输出。生成计划、自动寻找、爬取、角色研究等操作会把结果写入隐藏日志，并可通过“运行输出”小窗查看。
4. 微调训练页保留绑定角色和训练档位的快捷选择，其余路径和训练参数改为标题入口，训练日志通过“训练输出”小窗查看。
5. 登录页新增 `LoginSignalLines` 动态线条组件，扩大登录面板、调整标题和文案，使登录页更像产品入口。
6. 同步 `release/QwenRoleBot` 中的 `qt_ui.py` 和 `theme.py`。

## 验证

已运行：

```powershell
.\.venv\Scripts\python.exe -m compileall src main.py
.\.venv\Scripts\python.exe scripts\smoke_test.py
.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\main.py
```

结果：源码编译通过，`smoke test passed`，release 源码编译通过。另用 Qt offscreen 模式验证了主工作区和详情小窗可以正常构建。
