mod catalog;
mod engine;
mod error;
mod mcp;
#[cfg(test)]
mod tests;
mod web;
mod workspace;
use clap::{Parser, Subcommand};
use serde_json::{Value, json};
use std::{
    path::{Path, PathBuf},
    sync::Arc,
};
use workspace::Workspace;

/// Public patch numbers retain their four digits even when Cargo normalizes them.
fn release_version() -> &'static str {
    include_str!("../src/geophysics_forward_plotting/version.txt").trim()
}

#[derive(Parser)]
#[command(version = release_version(), about = "GFP Studio · 地球物理科研绘图与方法对比")]
struct Args {
    /// Data, inbox and export root. Defaults to .gfp in the launch directory.
    #[arg(long, env = "GFP_WORKSPACE", global = true, default_value = ".gfp")]
    workspace: PathBuf,
    /// Python executable with geophysics-forward-plotting[studio] installed.
    #[arg(long, env = "GFP_PYTHON", global = true)]
    python: Option<PathBuf>,
    #[command(subcommand)]
    command: Option<Command>,
}
#[derive(Subcommand)]
enum Command {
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
fn python() -> PathBuf {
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
fn print_json(value: Value) {
    println!(
        "{}",
        serde_json::to_string_pretty(&value).expect("valid JSON")
    )
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    if matches!(args.command, Some(Command::Catalog)) {
        print_json(catalog::catalog());
        return Ok(());
    }
    let ws = Arc::new(Workspace::open(args.workspace, args.python.unwrap_or_else(python)).await?);
    match args.command.unwrap_or(Command::Serve {
        port: 8765,
        open: true,
    }) {
        Command::Mcp => mcp::run(ws).await?,
        Command::Serve { port, open } => web::serve(ws, port, open).await?,
        Command::Doctor => {
            let info = ws.engine.call(json!({"op":"doctor"})).await?;
            error::ensure(
                info["figures"] == catalog::SPECS.len() && info["gfp"] == release_version(),
                "工作台与绘图引擎版本不匹配",
            )?;
            print_json(json!({"status":"ok","engine":info,"root":ws.root,"python":ws.python}));
        }
        Command::Import { path, options } => {
            error::ensure(
                path.metadata()?.is_file()
                    && path.metadata()?.len() <= workspace::UPLOAD_LIMIT as u64,
                "仅接受不超过 32 MiB 的普通文件",
            )?;
            let name = path
                .file_name()
                .ok_or_else(error::Error::missing)?
                .to_string_lossy()
                .to_string();
            print_json(
                ws.upload(
                    name,
                    serde_json::from_str(&options)?,
                    &tokio::fs::read(&path).await?,
                )
                .await?,
            );
        }
        Command::Render { file } => {
            let input: Value = serde_json::from_slice(&tokio::fs::read(file).await?)?;
            let req = serde_json::from_value(input.get("config").cloned().unwrap_or(input))?;
            print_json(ws.render(req, true).await?);
        }
        Command::Demo { figure } => {
            print_json(ws.render(catalog::Request::demo(&figure), true).await?)
        }
        Command::Catalog => unreachable!(),
    }
    Ok(())
}
