# Model load 1455 handling

- 识别 Windows 页面文件不足错误（os error 1455 / 页面文件太小），给出“虚拟内存不足，已切换演示模式”的可读提示。
- 预热失败后不再反复启动新的预热 worker，避免聊天发送时持续刷同一个加载失败日志。
- 演示模式回复会带出模型未加载原因，并提示增大 Windows 虚拟内存/页面文件或关闭高内存占用软件后重启。
- 同步更新 release/QwenRoleBot 源码，并通过 compileall、smoke test 和 Qt 离屏页面检查。
