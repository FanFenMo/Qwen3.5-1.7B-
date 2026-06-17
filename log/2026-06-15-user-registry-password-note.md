# 注册用户登记增加密码备注

## 目标

用户希望把密码加到 `docs/注册用户登记.md` 中。当前系统使用 PBKDF2 哈希保存密码，数据库没有保存明文密码，不能也不应该从哈希反推出真实密码。

## 执行方式

在注册用户登记文档中增加“密码/备注”列。管理员账号如果仍使用默认初始密码，就写出默认密码；如果已经修改，则标记为“已修改，未登记明文”。普通用户账号因为注册时没有保存明文，只能标记为“未保存明文，需要重置或手动登记”。

这样既能满足课程展示时看到账号密码备注的需求，也避免把密码哈希误当成真实密码写进文档。

## 结果

已完成。

`src/qwen_rolebot/user_registry.py` 已增加“密码/备注”列导出逻辑。当前 `docs/注册用户登记.md` 中，`admin` 账号经哈希校验确认仍使用默认初始密码，因此写入 `admin123456`；普通用户 `111` 的明文密码没有被系统保存，因此写为“未保存明文，需要重置或手动登记”。

已同步到 `release/QwenRoleBot/docs/注册用户登记.md` 和 release 源码。

验证结果：

- `.\.venv\Scripts\python.exe -m compileall src scripts main.py` 通过。
- `.\.venv\Scripts\python.exe -m compileall release\QwenRoleBot\src release\QwenRoleBot\scripts` 通过。
