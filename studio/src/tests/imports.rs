use super::*;

#[tokio::test]
async fn failed_import_and_abnormal_exit_leave_no_records() {
    let (dir, ws) = empty_workspace().await;
    for _ in 0..2 {
        let err = ws
            .upload(
                "a.npy".into(),
                Import::Direct(&Options::default()),
                &b"dummy"[..],
                None,
            )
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
    options.shape = Some(vec![8000, 8000]);
    assert!(options.validate("bin").is_ok());
    assert!(options.validate("dat").is_ok());
    options.shape = Some(vec![8000, 8001]);
    assert!(options.validate("bin").is_err());
}

#[test]
fn format_options_are_specific_and_keep_unicode_names() {
    let key: Options = serde_json::from_str(r#"{"key":"/\u5730\u9707/\u901f\u5ea6 A"}"#).unwrap();
    assert_eq!(key.key.as_deref(), Some("/地震/速度 A"));
    for ext in ["npz", "mat", "h5", "hdf5", "nc", "nc4"] {
        key.validate(ext).unwrap();
    }
    for ext in ["npy", "csv", "xlsx", "tsv", "xyz", "bin", "su"] {
        assert!(key.validate(ext).is_err());
    }
    let sheet: Options = serde_json::from_value(json!({"sheet":"测线 1", "header":false})).unwrap();
    sheet.validate("xlsx").unwrap();
    assert!(sheet.validate("csv").is_err());
    for delimiter in ["auto", "whitespace", "comma", "tab", "semicolon"] {
        let opts: Options =
            serde_json::from_value(json!({"header":true,"delimiter":delimiter})).unwrap();
        for ext in ["txt", "dat", "xyz"] {
            opts.validate(ext).unwrap();
        }
        assert!(opts.validate("tsv").is_err());
        assert!(opts.validate("csv").is_err());
    }
    for (ext, invalid) in [
        ("txt", json!({"delimiter":"|"})),
        ("npz", json!({"key":" \n"})),
        ("xlsx", json!({"sheet":""})),
        ("dat", json!({"shape":[1,2],"header":true})),
        ("su", json!({"shape":[1,2,3]})),
    ] {
        assert!(
            serde_json::from_value::<Options>(invalid)
                .unwrap()
                .validate(ext)
                .is_err()
        );
    }
}

#[tokio::test]
async fn streaming_upload_checks_length_and_never_publishes_partial_files() {
    let (dir, ws) = empty_workspace().await;
    let app = crate::http::router(ws.clone());
    let headers = [("x-gfp", "studio")];
    let uri = "/api/datasets?name=wave.NPY";
    let limit = (UPLOAD_LIMIT + 1).to_string();
    for uri in [uri, "/api/datasets/probe?name=wave.NPY"] {
        assert_eq!(
            request(&app, "POST", uri, &[], "file").await,
            StatusCode::FORBIDDEN
        );
        assert_eq!(
            request(&app, "POST", uri, &headers, "").await,
            StatusCode::UNPROCESSABLE_ENTITY
        );
        for (length, expected) in [
            (limit.as_str(), StatusCode::PAYLOAD_TOO_LARGE),
            ("2", StatusCode::BAD_REQUEST),
            ("12", StatusCode::BAD_REQUEST),
            ("oops", StatusCode::BAD_REQUEST),
        ] {
            let headers = [("x-gfp", "studio"), ("content-length", length)];
            assert_eq!(request(&app, "POST", uri, &headers, "file").await, expected);
        }
        let chunks = futures_util::stream::iter([
            Ok(Bytes::from(vec![1; 512 * 1024])),
            Err(io::Error::other("interrupted")),
        ]);
        assert_eq!(
            stream_request(&app, "POST", uri, &headers, Body::from_stream(chunks)).await,
            StatusCode::BAD_REQUEST
        );
        // The scientific worker is deliberately absent. Reaching it proves the former
        // 32 MiB body limit and the independent 64 KiB JSON extractor were bypassed.
        let chunk = Bytes::from(vec![2; 128 * 1024]);
        let chunks =
            futures_util::stream::iter((0..257).map(move |_| Ok::<_, io::Error>(chunk.clone())));
        assert_eq!(
            stream_request(&app, "POST", uri, &headers, Body::from_stream(chunks)).await,
            StatusCode::BAD_GATEWAY
        );
    }
    let headers = [
        ("x-gfp", "studio"),
        ("x-gfp-options", r#"{"key":"\u5730\u9707/\u9053 A"}"#),
    ];
    assert_eq!(
        request(&app, "POST", "/api/datasets?name=v.H5", &headers, "bytes").await,
        StatusCode::BAD_GATEWAY
    );
    assert_eq!(
        request(
            &app,
            "POST",
            "/api/datasets/probe?name=v.csv",
            &headers,
            "bytes"
        )
        .await,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    assert_eq!(
        request(&app, "POST", "/api/datasets/probe/invalid", &headers, "{}").await,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    let path = format!("/api/datasets/probe/{}", "f".repeat(32));
    assert_eq!(
        request(&app, "POST", &path, &headers, &" ".repeat(65537)).await,
        StatusCode::PAYLOAD_TOO_LARGE
    );
    for method in ["POST", "DELETE"] {
        assert_eq!(
            request(&app, method, &path, &headers, "{}").await,
            StatusCode::NOT_FOUND
        );
    }
    assert!(ws.list(DATA).await.unwrap().is_empty());
    assert_eq!(dir.path().join("tmp").read_dir().unwrap().count(), 0);
}

#[tokio::test]
async fn queued_uploads_release_capacity_after_abort_and_timeout() {
    let (dir, ws) = empty_workspace().await;
    let app = crate::http::router(ws.clone());
    let stalled = || {
        let app = app.clone();
        tokio::spawn(async move {
            let chunks = futures_util::stream::pending::<io::Result<Bytes>>();
            stream_request(
                &app,
                "POST",
                "/api/datasets?name=x.npy",
                &[("x-gfp", "studio")],
                Body::from_stream(chunks),
            )
            .await
        })
    };
    let first = stalled();
    let second = stalled();
    let tmp = dir.path().join("tmp");
    tokio::time::timeout(Duration::from_secs(5), async {
        while tmp.read_dir().unwrap().count() < 2 {
            tokio::task::yield_now().await;
        }
    })
    .await
    .unwrap();
    let uri = "/api/datasets?name=next.npy";
    let headers = [("x-gfp", "studio")];
    assert_eq!(
        request(&app, "POST", uri, &headers, "dummy").await,
        StatusCode::TOO_MANY_REQUESTS
    );
    first.abort();
    assert!(first.await.unwrap_err().is_cancelled());
    tokio::time::pause();
    assert_eq!(second.await.unwrap(), StatusCode::REQUEST_TIMEOUT);
    tokio::time::resume();
    assert_eq!(tmp.read_dir().unwrap().count(), 0);
    assert_eq!(
        request(&app, "POST", uri, &headers, "dummy").await,
        StatusCode::BAD_GATEWAY
    );
    assert!(ws.list(DATA).await.unwrap().is_empty());
}

#[tokio::test]
async fn local_import_keeps_inbox_and_does_not_copy_whole_volumes() {
    let (dir, ws) = empty_workspace().await;
    let inbox = dir.path().join("inbox");
    let path = inbox.join("trace.npy");
    std::fs::write(&path, b"npy").unwrap();
    let err = ws
        .import_inbox("trace.npy".into(), Options::default())
        .await
        .unwrap_err();
    assert_eq!(err.0, StatusCode::BAD_GATEWAY);
    assert_eq!(std::fs::read(&path).unwrap(), b"npy");
    assert!(ws.inbox_path("../trace.npy").await.is_err());
    assert!(ws.import_file(&inbox, Options::default()).await.is_err());
    let file = std::fs::File::create(&path).unwrap();
    file.set_len(UPLOAD_LIMIT + 1).unwrap();
    drop(file);
    let err = ws.import_file(&path, Options::default()).await.unwrap_err();
    assert_eq!(err.0, StatusCode::PAYLOAD_TOO_LARGE);
    let slice: Options = serde_json::from_value(json!({"slice":{"axis":0,"index":0}})).unwrap();
    let err = ws
        .import_inbox("trace.npy".into(), slice)
        .await
        .unwrap_err();
    assert_eq!(err.0, StatusCode::BAD_GATEWAY);
    assert!(ws.list(DATA).await.unwrap().is_empty());
    assert_eq!(dir.path().join("tmp").read_dir().unwrap().count(), 0);
}
