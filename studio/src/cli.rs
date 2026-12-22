//! Command line arguments and interpreter discovery.
use clap::{Parser, Subcommand};
use serde_json::Value;
use std::path::{Path, PathBuf};

#[derive(Parser)]
#[command(version = crate::release_version(), about = "GFP Studio · 地球物理科研绘图与方法对比")]
pub struct Args {
    /// Data, inbox and export root. Defaults to .gfp in the launch directory.
    #[arg(long, env = "GFP_WORKSPACE", global = true, default_value = ".gfp")]
    pub workspace: PathBuf,
    /// Python executable with geophysics-forward-plotting[studio] installed.
    #[arg(long, env = "GFP_PYTHON", global = true)]
    pub python: Option<PathBuf>,
    #[command(subcommand)]
    pub command: Option<Command>,
}
#[derive(Subcommand)]
pub enum Command {
    /// 在 127.0.0.1 启动本地服务
    Serve {
        #[arg(long, default_value_t = 8765)]
        port: u16,
        #[arg(long)]
        open: bool,
    },
    /// Start the local MCP server on stdio.
    Mcp,
    /// List all executable templates and example requests.
    Catalog,
    /// Verify the renderer, dependencies and workspace.
    Doctor,
    /// Inspect local variables, sheet names or volume geometry without importing the file.
    Probe { path: PathBuf },
    /// Import an input by path, optionally supplying JSON format options.
    Import {
        path: PathBuf,
        #[arg(long, default_value = "{}")]
        options: String,
    },
    /// Render a request JSON file or replay an export manifest.
    Render { file: PathBuf },
    /// Render a synthetic example by template ID.
    Demo { figure: String },
}
pub fn python() -> PathBuf {
    let path = if cfg!(windows) {
        ".venv/Scripts/python.exe"
    } else {
        ".venv/bin/python"
    };
    if let Ok(exe) = std::env::current_exe() {
        if let Some(folder) = exe.parent() {
            let runtime = folder.join(if cfg!(windows) {
                "runtime/python.exe"
            } else {
                "runtime/bin/python3"
            });
            if runtime.is_file() {
                return runtime;
            }
        }
        for dir in exe.ancestors().skip(1).take(3) {
            if dir.join("Cargo.toml").is_file() && dir.join(path).is_file() {
                return dir.join(path);
            }
        }
    }
    if Path::new(path).is_file() {
        return std::path::absolute(path).unwrap_or_else(|_| path.into());
    }
    PathBuf::from(if cfg!(windows) {
        "python.exe"
    } else {
        "python3"
    })
}
pub fn print_json(value: Value) {
    println!(
        "{}",
        serde_json::to_string_pretty(&value).expect("valid JSON")
    )
}
