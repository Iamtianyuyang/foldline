//! Same-origin, loopback-only API. No client-supplied filesystem paths.
use crate::{
    catalog::{self, Request},
    error::{Error, Result},
    workspace::{DATA, EXPORTS, Import, Options, Workspace},
};
use axum::{
    Json, Router,
    body::{Body, Bytes},
    extract::{DefaultBodyLimit, Path, Query, Request as HttpRequest, State},
    http::{HeaderMap, HeaderValue, StatusCode, header},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use futures_util::TryStreamExt;
use rust_embed::RustEmbed;
use serde::Deserialize;
use serde_json::{Value, json};
use std::sync::Arc;
use tokio::{fs, net::TcpListener};
use tokio_util::io::StreamReader;

type App = Arc<Workspace>;
const JSON_LIMIT: usize = 64 * 1024;
#[derive(RustEmbed)]
#[folder = "web/"]
struct Assets;

async fn local(request: HttpRequest, next: Next) -> Response {
    let headers = request.headers();
    let host = headers
        .get(header::HOST)
        .and_then(|v| v.to_str().ok())
        .unwrap_or("");
    let valid = matches!(host.split(':').next(), Some("127.0.0.1" | "localhost"));
    let origin_ok = headers
        .get(header::ORIGIN)
        .is_none_or(|o| o == format!("http://{host}").as_str());
    let safe_method = matches!(request.method().as_str(), "GET" | "HEAD")
        || headers.get("x-gfp").is_some_and(|v| v == "studio");
    if !valid
        || !origin_ok
        || !safe_method
        || headers
            .get("sec-fetch-site")
            .is_some_and(|v| v == "cross-site")
    {
        return Error(StatusCode::FORBIDDEN, "仅允许本机同源请求".into()).into_response();
    }
    let mut res = next.run(request).await;
    for (name, value) in [
        ("x-content-type-options", "nosniff"),
        ("referrer-policy", "no-referrer"),
        ("cache-control", "no-store"),
        ("cross-origin-resource-policy", "same-origin"),
        (
            "content-security-policy",
            "default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        ),
    ] {
        res.headers_mut()
            .insert(name, HeaderValue::from_static(value));
    }
    res
}

fn mime(name: &str) -> &'static str {
    match name.rsplit('.').next().unwrap_or_default() {
        "html" => "text/html; charset=utf-8",
        "js" => "text/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "pdf" => "application/pdf",
        "json" => "application/json",
        "csv" => "text/csv; charset=utf-8",
        "webp" => "image/webp",
        "zip" => "application/zip",
        "woff2" => "font/woff2",
        _ => "application/octet-stream",
    }
}
fn asset(path: &str) -> Result<Response> {
    let file = Assets::get(path).ok_or_else(Error::missing)?;
    Ok(([(header::CONTENT_TYPE, mime(path))], file.data.into_owned()).into_response())
}
fn attachment(file: &str, filename: &str, data: Vec<u8>) -> Response {
    let disp = if file == "preview.png" {
        "inline"
    } else {
        "attachment"
    };
    (
        [
            (header::CONTENT_TYPE, mime(file).to_owned()),
            (
                header::CONTENT_DISPOSITION,
                format!("{disp}; filename=\"{filename}\""),
            ),
        ],
        data,
    )
        .into_response()
}

#[derive(Deserialize)]
struct Upload {
    name: String,
}
async fn upload(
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
async fn probe(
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
async fn confirm_probe(
    State(ws): State<App>,
    Path(token): Path<String>,
    body: Bytes,
) -> Result<Json<Value>> {
    ws.confirm_probe(&token, serde_json::from_slice(&body)?)
        .await
        .map(Json)
}
async fn cancel_probe(State(ws): State<App>, Path(token): Path<String>) -> Result<StatusCode> {
    ws.cancel_probe(&token)
        .await
        .map(|_| StatusCode::NO_CONTENT)
}
async fn download(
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
async fn sample(
    State(ws): State<App>,
    Path((key, index)): Path<(String, usize)>,
) -> Result<Response> {
    let (name, data) = ws.example(&key, index).await?;
    Ok(attachment(&name, &name, data))
}
async fn status(State(ws): State<App>) -> Result<Json<Value>> {
    let engine = ws.engine.call(json!({"op":"doctor"})).await?;
    let exe = std::env::current_exe()?;
    let config = json!({"mcpServers":{"gfp-studio":{"command":exe,
        "args":["--workspace",ws.root,"--python",ws.python,"mcp"]}}});
    Ok(Json(
        json!({"engine":engine,"workspace":ws.root,"mcp":config}),
    ))
}
fn parse(body: &Bytes) -> Result<Request> {
    let mut de = serde_json::Deserializer::from_slice(body);
    let request = Request::deserialize(&mut de)?;
    de.end()?;
    Ok(request)
}
pub fn router(app: App) -> Router {
    Router::new()
        .merge(crate::volume::router())
        .route("/", get(|| async { asset("index.html") }))
        .route(
            "/assets/{*path}",
            get(|Path(path): Path<String>| async move { asset(&path) }),
        )
        .route(
            "/api/health",
            get(|| async { Json(json!({"status":"ok","version":crate::release_version()})) }),
        )
        .route("/api/status", get(status))
        .route(
            "/api/atlas.pdf",
            get(|| async {
                const PDF: &[u8] = include_bytes!("../output/pdf/geophysics-figure-atlas.pdf");
                (
                    [
                        (header::CONTENT_TYPE, "application/pdf"),
                        (
                            header::CONTENT_DISPOSITION,
                            "attachment; filename=\"geophysics-figure-atlas.pdf\"",
                        ),
                    ],
                    PDF,
                )
            }),
        )
        .route("/api/catalog", get(|| async { Json(catalog::catalog()) }))
        .route(
            "/api/schema",
            get(|| async { Json(schemars::schema_for!(Request)) }),
        )
        .route("/api/examples/{key}/{index}", get(sample))
        .route(
            "/api/datasets",
            get(|State(ws): State<App>| async move { ws.list(DATA).await.map(Json) }).post(upload),
        )
        .route("/api/datasets/probe", post(probe))
        .route(
            "/api/datasets/probe/{token}",
            post(confirm_probe).delete(cancel_probe),
        )
        .route(
            "/api/datasets/{id}",
            get(|State(ws): State<App>, Path(id): Path<String>| async move {
                ws.record(DATA, &id).await.map(Json)
            })
            .delete(|State(ws): State<App>, Path(id): Path<String>| async move {
                ws.remove(DATA, &id).await.map(|_| StatusCode::NO_CONTENT)
            }),
        )
        .route(
            "/api/preview",
            post(|State(ws): State<App>, body: Bytes| async move {
                ws.render(parse(&body)?, false).await.map(Json)
            }),
        )
        .route(
            "/api/exports",
            get(|State(ws): State<App>| async move { ws.list(EXPORTS).await.map(Json) }).post(
                |State(ws): State<App>, body: Bytes| async move {
                    ws.render(parse(&body)?, true).await.map(Json)
                },
            ),
        )
        .route(
            "/api/exports/{id}",
            get(|State(ws): State<App>, Path(id): Path<String>| async move {
                ws.record(EXPORTS, &id).await.map(Json)
            })
            .delete(|State(ws): State<App>, Path(id): Path<String>| async move {
                ws.remove(EXPORTS, &id)
                    .await
                    .map(|_| StatusCode::NO_CONTENT)
            }),
        )
        .route("/api/exports/{id}/{file}", get(download))
        .layer(DefaultBodyLimit::max(JSON_LIMIT))
        .layer(middleware::from_fn(local))
        .with_state(app)
}

pub async fn serve(ws: App, port: u16, open: bool) -> std::io::Result<()> {
    let listener = TcpListener::bind(("127.0.0.1", port)).await?;
    let url = format!("http://{}", listener.local_addr()?);
    println!("GFP Studio   {url}   ·   {}", ws.root.display());
    if open {
        let command = if cfg!(windows) {
            "explorer.exe"
        } else if cfg!(target_os = "macos") {
            "open"
        } else {
            "xdg-open"
        };
        if let Err(e) = std::process::Command::new(command).arg(&url).spawn() {
            eprintln!("请在浏览器中打开 {url} · {e}");
        }
    }
    axum::serve(listener, router(ws))
        .with_graceful_shutdown(async {
            let _ = tokio::signal::ctrl_c().await;
        })
        .await
}
