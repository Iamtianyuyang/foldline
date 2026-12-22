//! GFP Studio command line entry point.
mod cli;
mod domain;
mod error;
mod http;
mod mcp;
#[cfg(test)]
mod tests;

use clap::Parser;
use cli::{Args, Command, print_json, python};
use domain::workspace::Workspace;
use serde_json::json;
use std::sync::Arc;

/// Public patch numbers retain their four digits even when Cargo normalizes them.
pub(crate) fn release_version() -> &'static str {
    include_str!("../../src/geophysics_forward_plotting/version.txt").trim()
}

/// A dropped request cannot await cleanup. Hand the runtime thread back to Tokio
/// when possible; current-thread runtimes do not support block_in_place.
#[cfg(windows)]
fn blocking_cleanup<T>(cleanup: impl FnOnce() -> T) -> T {
    use tokio::runtime::{Handle, RuntimeFlavor};
    match Handle::try_current().map(|h| h.runtime_flavor()) {
        Ok(RuntimeFlavor::MultiThread) => tokio::task::block_in_place(cleanup),
        _ => cleanup(),
    }
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args = Args::parse();
    if matches!(args.command, Some(Command::Catalog)) {
        print_json(domain::catalog::catalog());
        return Ok(());
    }
    let ws = Arc::new(Workspace::open(args.workspace, args.python.unwrap_or_else(python)).await?);
    match args.command.unwrap_or(Command::Serve {
        port: 8765,
        open: true,
    }) {
        Command::Mcp => mcp::run(ws).await?,
        Command::Serve { port, open } => http::serve(ws, port, open).await?,
        Command::Doctor => {
            let info = ws.engine.call(json!({"op":"doctor"})).await?;
            error::ensure(
                info["figures"] == domain::catalog::SPECS.len() && info["gfp"] == release_version(),
                "工作台与绘图引擎版本不匹配",
            )?;
            print_json(json!({"status":"ok","engine":info,"root":ws.root,"python":ws.python}));
        }
        Command::Probe { path } => print_json(domain::volume::probe_file(&ws, &path).await?),
        Command::Import { path, options } => {
            print_json(
                ws.import_file(&path, serde_json::from_str(&options)?)
                    .await?,
            );
        }
        Command::Render { file } => {
            let input: serde_json::Value = serde_json::from_slice(&tokio::fs::read(file).await?)?;
            let req = serde_json::from_value(input.get("config").cloned().unwrap_or(input))?;
            print_json(ws.render(req, true).await?);
        }
        Command::Demo { figure } => print_json(
            ws.render(domain::catalog::Request::demo(&figure), true)
                .await?,
        ),
        Command::Catalog => unreachable!(),
    }
    Ok(())
}
