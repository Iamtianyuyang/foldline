# Foldline · Geophysical figures and method comparisons

Foldline (层迹) is a local workbench for publication figures and reproducible comparisons in geophysics. It ships as GFP Studio. The [Chinese project home](README.md) includes two recorded workflows and screenshots from the running app. The interface and the primary manuals are in Chinese.

[Download v0.2.0001 for Windows x64](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0001/GFP-Studio-0.2.0001-windows-x64.zip) · [SHA-256 checksums](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0001/SHA256SUMS.txt) · [Watch the demo](https://github.com/Iamtianyuyang/foldline/releases/download/v0.2.0001/GFP-Studio-0.2.0001-demo.mp4) · [Release notes](https://github.com/Iamtianyuyang/foldline/releases/tag/v0.2.0001)

The source preview adds direct [volume slicing and scientific file import](docs/studio.md#选择输入). The v0.2.0001 download above contains the previous release. Use the [source installation](docs/install.md#工作台源码) to try the new import workflow.

Extract the full ZIP to a writable folder, keep `runtime` next to `gfp-studio.exe` and double-click the executable. The editor opens a synthetic shot gather in your browser. Change the colormap or paper width in the right panel, or press `/` to search the figure gallery. Press Ctrl+C in the server window to stop the app.

| Task | Reference |
|---|---|
| Start the local workbench or set up Python | [Installation](docs/install.md) |
| Find a figure by its English name, physical units or identifier | [Catalog](docs/catalog.md) · [CSV](docs/catalog.csv) |
| Reproduce a comparison | [Example request](examples/studio/comparison.json) · [CLI](docs/subsystems/runtime.md) |
| Connect a local MCP client | [Configuration and tool arguments](docs/mcp.md) |
| Render from arrays or YAML, evaluate methods and explore volume data | [Python guide](docs/quickstart.md) · [Examples](examples/scripts/) |
| Use portable Agent Skills | [Canonical catalog](skills/) · [Integration](docs/agent-skills.md) |
| Contribute changes | [Repository rules](AGENTS.md) · [Engineering](docs/engineering.md) · [Architecture](docs/architecture.md) |

[All documentation](docs/README.md) · [License](LICENSE)
