use super::*;

#[test]
fn local_and_inbox_names_reject_device_aliases_and_alternate_streams() {
    for name in [
        "NUL.npy",
        "aux .bin",
        "conIN$.sgy",
        "ConOut$.su",
        "CON",
        "prn.nc",
        "COM1.a.npy",
        "LPT9.dat",
        "Lpt¹.npy",
        "COM².sgy",
        "com³.nc4",
        "cube.bin:part.npy",
        "trace.sgy::$DATA",
        "cube.npy.",
    ] {
        assert!(leaf(name).is_err(), "{name}");
        assert!(
            local_name(&Path::new("folder").join(name)).is_err(),
            "{name}"
        );
    }
    for name in [
        "COM10.sgy",
        "测线 1.npy",
        "convergence.csv",
        "auxiliary.dat",
    ] {
        leaf(name).unwrap();
    }
    #[cfg(windows)]
    for path in [
        r"C:\CON\test.npy",
        r"C:\base:stream\test.npy",
        r"\\.\C:\test.npy",
    ] {
        assert!(local_name(Path::new(path)).is_err());
    }
}

#[tokio::test]
async fn changed_local_source_fails_on_size_or_modified_time_alone() {
    let root = tempfile::tempdir().unwrap();
    let path = root.path().join("source.npy");
    std::fs::write(&path, b"abc").unwrap();
    let file = LocalSource::open(&path).await.unwrap();
    file.verify().unwrap();
    let handle = std::fs::File::options().write(true).open(&path).unwrap();
    handle
        .set_modified(file.modified + Duration::from_secs(5))
        .unwrap();
    assert_eq!(
        file.verify().unwrap_err().0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    handle.set_len(4).unwrap();
    handle.set_modified(file.modified).unwrap();
    assert_eq!(
        file.verify().unwrap_err().0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
}

#[cfg(unix)]
#[tokio::test]
async fn inbox_rejects_directory_and_file_symlinks() {
    use std::os::unix::fs::symlink;
    let root = tempfile::tempdir().unwrap();
    let ws = Workspace::open(root.path().join("work"), root.path().join("no-python"))
        .await
        .unwrap();
    let inbox = ws.root.join("inbox");
    std::fs::write(root.path().join("cube.npy"), b"abc").unwrap();
    symlink(root.path().join("cube.npy"), inbox.join("cube.npy")).unwrap();
    assert!(ws.inbox_path("cube.npy").await.is_err());
    std::fs::rename(&inbox, ws.root.join("old")).unwrap();
    symlink(root.path(), &inbox).unwrap();
    assert!(ws.inbox_dir().await.is_err());
    assert!(ws.inbox_path("cube.npy").await.is_err());
}

async fn staged_probe(ws: &Workspace) -> String {
    let file = Staged {
        dir: ws.stage().unwrap(),
        name: "测线.h5".to_owned(),
        ext: "h5".to_owned(),
    };
    std::fs::write(file.path(), b"abc").unwrap();
    let slot = ws.pending.reserve().unwrap();
    ws.pending.insert(file, slot).await
}

fn inspected() -> Value {
    json!({"size":3, "sha256":"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"})
}

#[cfg(windows)]
#[tokio::test]
async fn cancellation_waits_for_delayed_windows_file_unlock() {
    use std::os::windows::fs::OpenOptionsExt;
    let root = tempfile::tempdir().unwrap();
    let ws = Workspace::open(root.path().to_owned(), root.path().join("no-python"))
        .await
        .unwrap();
    let token = staged_probe(&ws).await;
    let path = ws.pending.acquire(&token).await.unwrap().0.path();
    let lock = std::fs::OpenOptions::new()
        .read(true)
        .share_mode(0)
        .open(&path)
        .unwrap();
    let release = std::thread::spawn(move || {
        std::thread::sleep(Duration::from_millis(45));
        drop(lock);
    });
    ws.cancel_probe(&token).await.unwrap();
    release.join().unwrap();
    assert!(!path.exists());
    assert_eq!(root.path().join("tmp").read_dir().unwrap().count(), 0);
}

#[tokio::test]
async fn probe_retry_busy_cancel_and_commit_are_mutually_exclusive() {
    let root = tempfile::tempdir().unwrap();
    let ws = Workspace::open(root.path().to_owned(), root.path().join("no-python"))
        .await
        .unwrap();
    let token = staged_probe(&ws).await;
    let wrong = Options {
        header: Some(true),
        ..Options::default()
    };
    assert_eq!(
        ws.confirm_probe(&token, wrong).await.unwrap_err().0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    let key = Options {
        key: Some("/速度 A".to_owned()),
        ..Options::default()
    };
    assert_eq!(
        ws.confirm_probe(&token, key.clone()).await.unwrap_err().0,
        StatusCode::BAD_GATEWAY
    );
    let (busy, _) = ws.pending.acquire(&token).await.unwrap();
    assert_eq!(
        ws.confirm_probe(&token, key.clone()).await.unwrap_err().0,
        StatusCode::CONFLICT
    );
    let (cancel, late) = tokio::join!(
        biased;
        ws.cancel_probe(&token),
        async {
            let ready = ws.prepare(&busy, key.fields(), inspected()).await.unwrap();
            let result = ws.pending.finish(&token, true, || ready.commit()).await;
            drop(busy);
            result.unwrap_err()
        },
    );
    cancel.unwrap();
    assert_eq!(late.0, StatusCode::NOT_FOUND);
    assert!(ws.list(DATA).await.unwrap().is_empty());
    assert_eq!(root.path().join("tmp").read_dir().unwrap().count(), 0);

    let token = staged_probe(&ws).await;
    let (file, _) = ws.pending.acquire(&token).await.unwrap();
    let ready = ws.prepare(&file, key.fields(), inspected()).await.unwrap();
    let rec = ws
        .pending
        .finish(&token, true, || ready.commit())
        .await
        .unwrap();
    drop(file);
    assert_eq!(rec["input"], "input.h5");
    assert_eq!(rec["options"], json!({"key":"/速度 A"}));
    assert_eq!(ws.list(DATA).await.unwrap(), vec![rec]);
    assert_eq!(
        ws.cancel_probe(&token).await.unwrap_err().0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        ws.confirm_probe(&token, key).await.unwrap_err().0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(root.path().join("tmp").read_dir().unwrap().count(), 0);
}

#[tokio::test]
async fn pending_files_are_bounded_process_local_and_expire_without_traffic() {
    let root = tempfile::tempdir().unwrap();
    let open = || Workspace::open(root.path().to_owned(), root.path().join("no-python"));
    let ws = open().await.unwrap();
    let other = open().await.unwrap();
    let token = staged_probe(&ws).await;
    assert_eq!(
        other.cancel_probe(&token).await.unwrap_err().0,
        StatusCode::NOT_FOUND
    );
    for _ in 0..3 {
        staged_probe(&ws).await;
    }
    let err = ws
        .upload("f.xlsx".into(), Import::Probe, &b"unused"[..], None)
        .await
        .unwrap_err();
    assert_eq!(err.0, StatusCode::TOO_MANY_REQUESTS);
    let count = || root.path().join("tmp").read_dir().unwrap().count();
    assert_eq!(count(), 4);
    ws.cancel_probe(&token).await.unwrap();
    assert_eq!(count(), 3);
    tokio::time::pause();
    tokio::time::advance(PROBE_LIFETIME + Duration::from_secs(1)).await;
    tokio::task::yield_now().await;
    assert_eq!(count(), 0);
    assert_eq!(ws.pending.slots.available_permits(), 4);
}
