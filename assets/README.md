# 资源文件说明

请把用户提供的黑花图片保存为：

```text
assets/black_flower_logo.png
```

PySide6 动态 UI 会在守岸人/黑海岸相关角色下优先加载这张图片作为右侧角色徽记。若该文件不存在，程序会使用内置绘制版作为备用，以保证程序能正常启动。其他角色会显示由角色名生成的抽象流光徽记。

如果希望给通用动态 UI 提供一张背景纹理，可以保存为：

```text
assets/flow_background.png
```

如果仍想沿用用户提供的真实黑海岸场景图，也可以保存为：

```text
assets/blackshore_background.png
```

程序会优先使用通用 `flow_background.png`；如果只存在旧的黑海岸图，也只会把它低透明叠加，再绘制流动轨道和 UI 面板。
