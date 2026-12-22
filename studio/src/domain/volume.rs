//! Volume probes shared by the HTTP API and the command line.
use crate::domain::workspace::{LocalSource, Workspace};
use crate::error::{Result, ensure};
use serde_json::{Value, json};
use std::path::Path;

pub(crate) async fn describe(ws: &Workspace, input: &LocalSource) -> Result<Value> {
    let mut data = ws
        .engine
        .call(json!({"op":"probe", "path":input.path}))
        .await?;
    input.verify()?;
    ensure(data.is_object(), "无法读取文件信息")?;
    data["name"] = json!(input.name);
    data["size"] = json!(input.size);
    Ok(data)
}

pub async fn probe_file(ws: &Workspace, path: &Path) -> Result<Value> {
    describe(ws, &LocalSource::open(path).await?).await
}
