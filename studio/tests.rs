//! Request validation must run before any scientific code or untrusted path access.
use crate::{
    catalog, web,
    workspace::{DATA, EXPORTS, Options, Workspace, leaf},
};
use axum::{
    Router,
    body::Body,
    http::{Request, StatusCode},
};
use serde_json::json;
use std::sync::Arc;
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
    let mut builder = Request::builder().uri(uri).method(method);
    if !extra.iter().any(|(name, _)| *name == "host") {
        builder = builder.header("host", "127.0.0.1:8765");
    }
    for (k, v) in extra {
        builder = builder.header(*k, *v)
    }
    let req = builder.body(Body::from(body.to_string())).unwrap();
    app.clone().oneshot(req).await.unwrap().status()
}

#[tokio::test]
async fn static_assets_and_schema_work_without_python() {
    let (_dir, ws) = empty_workspace().await;
    let app = web::router(ws);
    for route in [
        "/",
        "/assets/main.js",
        "/api/health",
        "/api/catalog",
        "/api/schema",
    ] {
        assert_eq!(request(&app, "GET", route, &[], "").await, StatusCode::OK);
    }
    for spec in catalog::SPECS.iter() {
        let path = format!("/assets/thumbs/{}.webp", spec.id);
        assert_eq!(request(&app, "GET", &path, &[], "").await, StatusCode::OK);
    }
    assert_eq!(
        request(&app, "GET", "/api/status", &[], "").await,
        StatusCode::BAD_GATEWAY
    );
    assert_eq!(
        request(&app, "GET", "/assets/missing.png", &[], "").await,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn local_and_same_origin_only() {
    let (_dir, ws) = empty_workspace().await;
    let app = web::router(ws);
    for (key, value) in [
        ("host", "localhost.example"),
        ("host", "127.0.0.1.local"),
        ("origin", "http://localhost:8765"),
        ("sec-fetch-site", "cross-site"),
    ] {
        assert_eq!(
            request(&app, "GET", "/api/health", &[(key, value)], "").await,
            StatusCode::FORBIDDEN
        );
    }
    for method in ["POST", "DELETE"] {
        assert_eq!(
            request(&app, method, "/api/preview", &[], "{}").await,
            StatusCode::FORBIDDEN
        );
    }
    let headers = [("origin", "http://127.0.0.1:8765"), ("x-gfp", "studio")];
    for body in [
        r#"{"figure":"shot_record","source":"demo"}[]"#,
        r#"{"figure":"x","source":"data","path":"private"}"#,
    ] {
        assert_eq!(
            request(&app, "POST", "/api/preview", &headers, body).await,
            StatusCode::UNPROCESSABLE_ENTITY
        );
    }
    assert_eq!(
        request(&app, "POST", "/api/preview", &headers, &" ".repeat(65537)).await,
        StatusCode::PAYLOAD_TOO_LARGE
    );
}

#[tokio::test]
async fn failed_import_and_abnormal_exit_leave_no_records() {
    let (dir, ws) = empty_workspace().await;
    for _ in 0..2 {
        let err = ws
            .upload("a.npy".into(), Options::default(), b"dummy")
            .await
            .unwrap_err();
        assert_eq!(err.0, StatusCode::BAD_GATEWAY);
    }
    assert!(ws.list(DATA).await.unwrap().is_empty());
    assert!(ws.list(EXPORTS).await.unwrap().is_empty());
    assert_eq!(dir.path().join("tmp").read_dir().unwrap().count(), 0);
    assert!(ws.file(&"b".repeat(32), "../raw.npy").await.is_err());
    assert!(ws.remove(DATA, "../inbox").await.is_err());
    assert!(dir.path().join("inbox").is_dir());
}

#[test]
fn accepted_names_and_binary_options() {
    for name in ["a.npy", "炮集 15.sgy"] {
        assert!(leaf(name).is_ok())
    }
    for name in [
        "",
        "./shot.npy",
        "C:\\x.su",
        "/tmp/a.bin",
        "x:y",
        "a\n.csv",
        "..",
        ".x",
        "a ",
    ] {
        assert!(leaf(name).is_err())
    }
    let mut options: Options = serde_json::from_value(json!({
        "endianness":"big","order":"F","shape":[400,500],"dtype":"float32","offset":32,
    }))
    .unwrap();
    assert!(options.validate("bin").is_ok());
    for ext in ["csv", "exe", "su", "npy", "sgy"] {
        assert!(options.validate(ext).is_err());
    }
    options.shape = Some(vec![4000, 4000]);
    assert!(options.validate("bin").is_err());
}

#[test]
fn comparison_requires_explicit_semantics() {
    let valid = json!({
        "figure":"multi_method_comparison","source":"data","vertical":"time","field":"pressure",
        "datasets":["a".repeat(32),"b".repeat(32)],"methods":["Observed","Computed"],
        "sampling":{"x0":-5,"y0":0,"dx":0.01,"dy":0.002,"order":"yx"},
        "clim":[-20,20],"profile_at":0,"region":[-2,3,0,0.5],"residuals":"signed"
    });
    let resolve = |v| {
        serde_json::from_value::<catalog::Request>(v)
            .unwrap()
            .resolve()
    };
    assert!(resolve(valid.clone()).is_ok());
    for (k, v) in [
        ("methods", json!(["x", "X"])),
        ("methods", json!(["x", "=1"])),
        ("vertical", json!("map")),
        ("vertical", json!(null)),
        ("clim", json!([-2, 5])),
        ("clim", json!([0, 0])),
        ("region", json!([1, 1, 0, 1])),
        ("residuals", json!("bad")),
        ("width", json!(3.5)),
        ("dpi", json!(96)),
        ("palette", json!("magma")),
    ] {
        let mut candidate = valid.clone();
        candidate[k] = v;
        assert!(resolve(candidate).is_err(), "invalid field {k}");
    }
}
