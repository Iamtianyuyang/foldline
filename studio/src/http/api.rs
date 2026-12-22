//! Dataset, export, preview, sample and status handlers.
use super::{App, JSON_LIMIT, assets::attachment};
use crate::domain::{
    catalog::{self, Request},
    workspace::{EXPORTS, Import, Options},
};
use crate::error::{Error, Result};
use axum::{
    Json,
    body::{Body, Bytes},
    extract::{Path, Query, State},
    http::{HeaderMap, StatusCode, header},
    response::Response,
};
use futures_util::TryStreamExt;
use serde::Deserialize;
use serde_json::{Value, json};
use tokio::fs;
use tokio_util::io::StreamReader;

#[derive(Deserialize)]
pub(crate) struct Upload {
    name: String,
}
pub(crate) async fn upload(
    State(ws): State<App>,
    Query(args): Query<Upload>,
    headers: HeaderMap,
    body: Body,
) -> Result<Json<Value>> {
    let options: Options = match headers.get("x-gfp-options") {
        Some(v) if v.as_bytes().len() > JSON_LIMIT => {
            return Err(Error(
                StatusCode::PAYLOAD_TOO_LARGE,
                "文件参数超过 64 KiB".into(),
            ));
        }
        Some(v) => serde_json::from_slice(v.as_bytes())?,
        None => Options::default(),
    };
    receive(ws, args.name, Import::Direct(&options), headers, body).await
}
pub(crate) async fn probe(
    State(ws): State<App>,
    Query(args): Query<Upload>,
    headers: HeaderMap,
    body: Body,
) -> Result<Json<Value>> {
    receive(ws, args.name, Import::Probe, headers, body).await
}
async fn receive(
    ws: App,
    name: String,
    mode: Import<'_>,
    headers: HeaderMap,
    body: Body,
) -> Result<Json<Value>> {
    let expected = headers
        .get(header::CONTENT_LENGTH)
        .map(|v| {
            v.to_str()
                .ok()
                .and_then(|s| s.parse::<u64>().ok())
                .ok_or_else(|| Error(StatusCode::BAD_REQUEST, "无效的 Content-Length".into()))
        })
        .transpose()?;
    // Raw Body bypasses the small configuration extractor. Workspace counts actual bytes.
    let reader = StreamReader::new(body.into_data_stream().map_err(std::io::Error::other));
    ws.upload(name, mode, reader, expected).await.map(Json)
}
pub(crate) async fn confirm_probe(
    State(ws): State<App>,
    Path(token): Path<String>,
    body: Bytes,
) -> Result<Json<Value>> {
    ws.confirm_probe(&token, serde_json::from_slice(&body)?)
        .await
        .map(Json)
}
pub(crate) async fn cancel_probe(
    State(ws): State<App>,
    Path(token): Path<String>,
) -> Result<StatusCode> {
    ws.cancel_probe(&token)
        .await
        .map(|_| StatusCode::NO_CONTENT)
}
pub(crate) async fn download(
    State(ws): State<App>,
    Path((id, file)): Path<(String, String)>,
) -> Result<Response> {
    let bytes = fs::read(ws.file(&id, &file).await?).await?;
    let info = ws.record(EXPORTS, &id).await?;
    let key = spec_key(&info)?;
    let stem = if info["config"]["source"] == "demo" {
        "synthetic-"
    } else {
        ""
    };
    Ok(attachment(
        &file,
        &format!("{stem}{key}-{}-{file}", &id[..8]),
        bytes,
    ))
}
fn spec_key(info: &Value) -> Result<String> {
    Ok(
        catalog::spec(info["config"]["figure"].as_str().unwrap_or(""))?
            .id
            .clone(),
    )
}
pub(crate) async fn sample(
    State(ws): State<App>,
    Path((key, index)): Path<(String, usize)>,
) -> Result<Response> {
    let (name, data) = ws.example(&key, index).await?;
    Ok(attachment(&name, &name, data))
}
pub(crate) async fn status(State(ws): State<App>) -> Result<Json<Value>> {
    let engine = ws.engine.call(json!({"op":"doctor"})).await?;
    let exe = std::env::current_exe()?;
    let config = json!({"mcpServers":{"gfp-studio":{"command":exe,
        "args":["--workspace",ws.root,"--python",ws.python,"mcp"]}}});
    Ok(Json(
        json!({"engine":engine,"workspace":ws.root,"mcp":config}),
    ))
}
pub(crate) fn parse(body: &Bytes) -> Result<Request> {
    let mut de = serde_json::Deserializer::from_slice(body);
    let request = Request::deserialize(&mut de)?;
    de.end()?;
    Ok(request)
}
