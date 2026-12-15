# GFP Studio · Foldline

GFP Studio is a local workbench for publication figures and reproducible comparisons in geophysics. The [Chinese project home](README.md) includes two recorded workflows and screenshots from the running app. The interface and the primary manuals are in Chinese. The current source opens the Foldline (层迹) editor on a synthetic shot gather. The v0.2.0 download and video below show the earlier gallery-first version.

[Download GFP Studio for Windows x64](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-Studio-0.2.0-windows-x64.zip) · [Watch the 36-second demo](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/download/v0.2.0/GFP-Studio-0.2.0-demo.mp4) · [Release notes](https://github.com/Iamtianyuyang/geophysics-forward-plotting/releases/tag/v0.2.0)

Extract the full ZIP to a writable folder, keep `runtime` next to `gfp-studio.exe` and double-click the executable. A local browser window opens. Press Ctrl+C in the server window to stop it.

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
