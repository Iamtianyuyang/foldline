//! Same-origin, loopback-only API. No client-supplied filesystem paths.
mod api;
mod assets;
pub mod volume;

use crate::{
    domain::{
        catalog::{self, Request},
        workspace::{DATA, EXPORTS, Workspace},
    },
    error::Error,
};
use api::{cancel_probe, confirm_probe, download, parse, probe, sample, status, upload};
use assets::asset;
use axum::{
    Json, Router,
    body::Bytes,
    extract::{DefaultBodyLimit, Path, Request as HttpRequest, State},
    http::{HeaderValue, StatusCode, header},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use serde_json::json;
use std::sync::Arc;
use tokio::net::TcpListener;

pub(crate) type App = Arc<Workspace>;
pub(crate) const JSON_LIMIT: usize = 64 * 1024;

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

pub fn router(app: App) -> Router {
    Router::new()
        .merge(volume::router())
        .route("/", get(|| async { asset("index.html") }))
        .route(
            "/assets/{*path}",
            get(|Path(path): Path<String>| async move { asset(&format!("assets/{path}")) }),
        )
        .route(
            "/api/health",
            get(|| async { Json(json!({"status":"ok","version":crate::release_version()})) }),
        )
        .route("/api/status", get(status))
        .route(
            "/api/atlas.pdf",
            get(|| async {
                const PDF: &[u8] =
                    include_bytes!("../../../output/pdf/geophysics-figure-atlas.pdf");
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
