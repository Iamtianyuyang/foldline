# 安装与启动

## Windows 免安装包

从[项目首页](../README.md#启动工作台)下载 Windows x64 免安装包。将整个 ZIP 解压到可写的新目录，保留程序旁的 `runtime` 目录。双击 `gfp-studio.exe`，层迹 Foldline 会打开一张合成单炮记录。第一次运行可能需要建立字体缓存。关闭网页不会停止服务，在服务窗口按 Ctrl+C 退出。

在解压目录的 PowerShell 内执行 `.\gfp-studio.exe doctor`，核对 `root` 和 `python`。若默认端口被占用，可运行 `.\gfp-studio.exe serve --port 0 --open` 让系统选择空闲端口，或指定 `--port 8766`。本地生成的预览目录旁另有同名 `.cmd` 启动入口。包内示例、数据保管和重绘见[工作台手册](studio.md)。单独复制 Rust 可执行文件不会复制解释器和绘图依赖。

## 工作台源码

[三维切片和新增导入格式](studio.md#选择输入)随源码预览提供。同步时保留 `--extra studio`，安装 NumPy、SciPy、h5py、segyio、openpyxl 和 defusedxml 等运行依赖。升级已有工作区前先将运行环境与锁文件同步。

从 [foldline 仓库](https://github.com/Iamtianyuyang/foldline)获取源码，按[首页启动步骤](../README.md#启动工作台)构建并运行。发行包沿用 GFP Studio 名称，可执行文件名为 `gfp-studio`。

浏览器资源由 Rust 提供，无需 Node.js。只使用支持兼容渲染的静态二维功能时，可从同步命令去掉 `--extra cigvis`。修改内嵌资源或更新目录后重新构建。要同时运行测试、图谱和打包工具，请直接创建[开发环境](engineering.md#工作站开发环境)。

`--workspace` 与 `--python` 可指定工作区和解释器。自检失败时按[解释器选择顺序](subsystems/runtime.md#状态管理)核对实际环境。若使用 MCP，请同时检查客户端中的绝对路径。

## 仅安装 Python 绘图包

使用 Python 3.11 或更高版本，在仓库根目录的隔离环境中按需选择一种安装方式。

```bash
python -m pip install -e ".[plot,cli,seismic-io]"
gfp --version
gfp skills
```

也可使用仓库的 Conda 环境。该配置包含 Deepwave 与 CIGVis 相关依赖，规模大于静态绘图所需环境。

```bash
conda env create -f environment.yml
conda activate geophysics-forward-plotting
```

| 用途 | [可选依赖组](../pyproject.toml) |
|---|---|
| Python 二维图与地震文件 | `plot`、`seismic-io` |
| 工作台绘图进程 | `studio`，按需加入 `cigvis` |
| 三维、切片或浏览器三维 | 按接口选择 `cigvis-3d`、`sliceviewer`、`viser`，具体环境还需具备相应的图形能力 |
| 维护与验收 | `dev`、`e2e`、`atlas` |
| 正演示例中的可选计算 | `deepwave` |

入口验证见[Python 快速上手](quickstart.md)和[Agent Skills 管理](agent-skills.md)。安装 Python 包不会构建 Rust 工作台。
