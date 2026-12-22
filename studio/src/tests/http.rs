use super::*;

#[tokio::test]
async fn static_assets_and_schema_work_without_python() {
    let (_dir, ws) = empty_workspace().await;
    let app = crate::http::router(ws);
    for route in [
        "/",
        "/assets/js/main.js",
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
    let app = crate::http::router(ws);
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
