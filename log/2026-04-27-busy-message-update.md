# 模型忙碌提示文案修改

## 本次目标

用户希望把真实模型加载/生成时的 busy 提示：

```text
本地 Qwen3.5 正在加载或生成上一条回复。先别连续发送，我会等星环校准完成；请稍后再问一次。
```

改成更短的：

```text
我在处理...请等我一下
```

## 实施内容

修改 `src/qwen_rolebot/llm_core.py` 中真实模型互斥锁命中时返回的提示文案。保持互斥锁逻辑不变。

## 实际执行记录

已完成文案修改。真实模型正在加载或生成时，新的并发请求会返回：

```text
我在处理...请等我一下
```

已执行：

```powershell
.\.venv\Scripts\python.exe -m compileall main.py src scripts
```

并用并发模拟验证 busy 文案命中，结果包含 `我在处理...请等我一下`。随后执行 `scripts/package_release.ps1`，release 已同步。
