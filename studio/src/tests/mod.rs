//! Request validation must run before any scientific code or untrusted path access.
mod figures;
mod http;
mod imports;
mod volume;
mod workspace;

use crate::domain::{
    catalog,
    workspace::{
        DATA, EXPORTS, Import, LocalSource, Options, PROBE_LIFETIME, Staged, UPLOAD_LIMIT,
        Workspace, leaf, local_name,
    },
};
use axum::{
    Router,
    body::{Body, Bytes},
    http::{Request, StatusCode},
};
use serde_json::{Value, json};
use std::{io, path::Path, sync::Arc, time::Duration};
use tempfile::{TempDir, tempdir};
use tower::ServiceExt;

async fn empty_workspace() -> (TempDir, Arc<Workspace>) {
    let root = tempdir().unwrap();
    let ws = Workspace::open(root.path().to_owned(), root.path().join("missing-python"))
        .await
        .unwrap();
    (root, Arc::new(ws))
}

async fn request(
    app: &Router,
    method: &str,
    uri: &str,
    extra: &[(&str, &str)],
    body: &str,
) -> StatusCode {
    stream_request(app, method, uri, extra, Body::from(body.to_string())).await
}

async fn stream_request(
    app: &Router,
    method: &str,
    uri: &str,
    extra: &[(&str, &str)],
    body: Body,
) -> StatusCode {
    let mut builder = Request::builder().uri(uri).method(method);
    if !extra.iter().any(|(name, _)| *name == "host") {
        builder = builder.header("host", "127.0.0.1:8765");
    }
    for (k, v) in extra {
        builder = builder.header(*k, *v)
    }
    let req = builder.body(body).unwrap();
    app.clone().oneshot(req).await.unwrap().status()
}
