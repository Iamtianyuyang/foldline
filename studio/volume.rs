//! Local volume access. The browser receives an expiring handle, never a path.
use crate::{
    error::{Error, Result, ensure},
    workspace::{
        LocalSource, Options, Selections, Staged, Workspace, expired, leaf, verify_removed,
    },
};
use axum::{
    Extension, Json, Router,
    body::Bytes,
    extract::{Path as Param, State},
    http::StatusCode,
    routing::{get, post},
};
use serde::Deserialize;
use serde_json::{Value, json};
use std::{
    path::{Path, PathBuf},
    sync::Arc,
    time::Duration,
};
use tokio::{
    fs,
    sync::{Mutex, OwnedSemaphorePermit, Semaphore},
};

const VOLUME_EXTENSIONS: &[&str] = &[
    "npy", "bin", "dat", "sgy", "segy", "su", "h5", "hdf5", "nc", "nc4", "mat",
];
const LIFETIME: Duration = Duration::from_secs(15 * 60);
type App = Arc<Workspace>;

struct Sessions {
    files: Selections<Selected>,
    picker: Arc<Mutex<()>>,
    previews: Arc<Semaphore>,
}

impl Default for Sessions {
    fn default() -> Self {
        Self {
            files: Selections::new(16, LIFETIME),
            picker: Arc::default(),
            previews: Arc::new(Semaphore::new(2)),
        }
    }
}

struct Selected {
    source: LocalSource,
    preview: Option<Preview>,
    // Set before the first await that can leave a partially written snapshot.
    temporary: Option<PathBuf>,
}

// Some planes span millions of trace records. Keep only the selected samples,
// at most two unpublished snapshots per server, and no open source file handle.
struct Preview {
    file: Staged,
    record: Value,
    _slot: OwnedSemaphorePermit,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Selection {
    name: Option<String>,
    #[serde(default)]
    pick: bool,
}

fn is_volume(name: &str) -> bool {
    name.rsplit_once('.')
        .is_some_and(|(_, ext)| VOLUME_EXTENSIONS.contains(&ext.to_ascii_lowercase().as_str()))
}

async fn describe(ws: &Workspace, input: &LocalSource) -> Result<Value> {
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

async fn available(State(ws): State<App>) -> Result<Json<Value>> {
    let mut entries = fs::read_dir(ws.inbox_dir().await?).await?;
    let mut names = Vec::new();
    while let Some(entry) = entries.next_entry().await? {
        let Ok(name) = entry.file_name().into_string() else {
            continue;
        };
        if is_volume(&name) && leaf(&name).is_ok() && entry.file_type().await?.is_file() {
            names.push(name);
        }
        if names.len() == 500 {
            break;
        }
    }
    names.sort();
    Ok(Json(json!({"picker":cfg!(windows), "inbox":names})))
}

#[cfg(windows)]
fn pick() -> Result<Option<PathBuf>> {
    use std::{ffi::OsString, os::windows::ffi::OsStringExt};
    use windows_sys::Win32::UI::Controls::Dialogs::{
        CommDlgExtendedError, GetOpenFileNameW, OFN_DONTADDTORECENT, OFN_EXPLORER,
        OFN_FILEMUSTEXIST, OFN_HIDEREADONLY, OFN_NOCHANGEDIR, OFN_PATHMUSTEXIST, OPENFILENAMEW,
    };
    let mut path = vec![0u16; 32768];
    let title: Vec<u16> = "层迹 Foldline · 选择本机三维数据体\0"
        .encode_utf16()
        .collect();
    let patterns = VOLUME_EXTENSIONS
        .iter()
        .map(|e| format!("*.{e}"))
        .collect::<Vec<_>>();
    let filter: Vec<u16> = format!("三维数据体\0{}\0\0", patterns.join(";"))
        .encode_utf16()
        .collect();
    let mut dialog = OPENFILENAMEW {
        lStructSize: size_of::<OPENFILENAMEW>() as u32,
        lpstrFilter: filter.as_ptr(),
        nFilterIndex: 1,
        lpstrFile: path.as_mut_ptr(),
        nMaxFile: path.len() as u32,
        lpstrTitle: title.as_ptr(),
        Flags: OFN_EXPLORER
            | OFN_HIDEREADONLY
            | OFN_FILEMUSTEXIST
            | OFN_PATHMUSTEXIST
            | OFN_NOCHANGEDIR
            | OFN_DONTADDTORECENT,
        ..Default::default()
    };
    // SAFETY: the dialog is synchronous. Each UTF-16 buffer remains live for
    // the entire call, and nMaxFile exactly matches the writable buffer.
    if unsafe { GetOpenFileNameW(&mut dialog) } == 0 {
        // SAFETY: read the previous common dialog error on the same thread.
        if unsafe { CommDlgExtendedError() } != 0 {
            return Err(Error::invalid(
                "无法打开文件选择窗口，请使用 inbox 或命令行",
            ));
        }
        return Ok(None);
    }
    let end = path
        .iter()
        .position(|v| *v == 0)
        .ok_or_else(Error::missing)?;
    Ok(Some(OsString::from_wide(&path[..end]).into()))
}

#[cfg(not(windows))]
fn pick() -> Result<Option<PathBuf>> {
    Err(Error::invalid("当前系统请使用 inbox 或命令行选择三维文件"))
}

async fn select(
    State(ws): State<App>,
    Extension(sessions): Extension<Arc<Sessions>>,
    body: Bytes,
) -> Result<Json<Value>> {
    let selection: Selection = serde_json::from_slice(&body)?;
    let path = match (selection.name, selection.pick) {
        (Some(name), false) => ws.inbox_path(&name).await?,
        (None, true) => {
            let guard = sessions.picker.clone().try_lock_owned().map_err(|_| {
                Error(
                    StatusCode::CONFLICT,
                    "已有文件选择窗口，请先完成选择".into(),
                )
            })?;
            let chosen = tokio::task::spawn_blocking(move || {
                let _guard = guard;
                pick()
            })
            .await
            .map_err(|_| Error::engine("系统文件选择失败"))??;
            let Some(path) = chosen else {
                return Ok(Json(json!({"cancelled":true})));
            };
            path
        }
        _ => return Err(Error::invalid("请选择本机文件或提供一个 inbox 文件名")),
    };
    let input = LocalSource::open(&path).await?;
    ensure(is_volume(&input.name), "此格式不支持三维切片")?;
    let slot = sessions.files.reserve()?;
    let mut data = describe(&ws, &input).await?;
    if let Some(choices) = data["choices"].as_array_mut()
        && !choices.is_empty()
    {
        choices.retain(|c| c["shape"].as_array().is_some_and(|s| s.len() == 3));
        ensure(
            !choices.is_empty(),
            "文件没有可用的三维数组，请使用普通文件导入",
        )?;
    }
    let selected = Selected {
        source: input,
        preview: None,
        temporary: None,
    };
    data["token"] = json!(sessions.files.insert(selected, slot).await);
    Ok(Json(data))
}

async fn operate(
    ws: App,
    sessions: Arc<Sessions>,
    token: String,
    body: Bytes,
    preview: bool,
) -> Result<Json<Value>> {
    let options: Options = serde_json::from_slice(&body)?;
    let (mut selected, mut cancelled) = sessions.files.acquire(&token).await?;
    let Selected {
        source,
        preview: saved,
        temporary,
    } = &mut *selected;
    source.verify()?;
    source.validate_slice(&options)?;
    let run = async {
        if preview {
            *saved = None;
            let slot = sessions.previews.clone().try_acquire_owned().ok();
            let mut message = json!({
                "op":"slice", "path":source.path, "options":options.fields(), "preview":true
            });
            let stage = if let Some(slot) = slot {
                let file = ws.snapshot(&source.name)?;
                *temporary = Some(file.directory().to_owned());
                message["folder"] = json!(file.directory());
                Some((file, slot))
            } else {
                None
            };
            let mut reply = ws.engine.call(message).await?;
            let record = reply.as_object_mut().and_then(|r| r.remove("snapshot"));
            return sessions
                .files
                .finish(&token, false, || {
                    source.verify()?;
                    if let (Some((file, slot)), Some(record)) = (stage, record)
                        && record["volume"]["options"] == options.fields()
                    {
                        *saved = Some(Preview {
                            file,
                            record,
                            _slot: slot,
                        });
                    }
                    Ok(Json(reply))
                })
                .await;
        }
        let _slot = ws.import_slot()?;
        let cached = saved
            .take()
            .filter(|p| p.record["volume"]["options"] == options.fields());
        let snapshot;
        let ready = if let Some(preview) = cached {
            snapshot = preview.file;
            ws.reuse_slice(&snapshot, preview.record).await?
        } else {
            snapshot = ws.snapshot(&source.name)?;
            *temporary = Some(snapshot.directory().to_owned());
            ws.prepare_slice(&snapshot, &source.path, &options).await?
        };
        sessions
            .files
            .finish(&token, true, || {
                source.verify()?;
                ready.commit().map(Json)
            })
            .await
    };
    tokio::select! {
        biased;
        _ = cancelled.changed() => Err(expired()),
        result = run => result,
    }
}

async fn cancel(
    Extension(sessions): Extension<Arc<Sessions>>,
    Param(token): Param<String>,
) -> Result<StatusCode> {
    let mut selection = sessions.files.cancel(&token).await?;
    selection.preview = None;
    if let Some(path) = &selection.temporary {
        verify_removed(path).await?;
    }
    Ok(StatusCode::NO_CONTENT)
}

pub fn router() -> Router<Arc<Workspace>> {
    Router::new()
        .route("/api/volumes", get(available).post(select))
        .route(
            "/api/volumes/{token}/preview",
            post(
                |State(ws): State<App>,
                 Extension(sessions): Extension<Arc<Sessions>>,
                 Param(token): Param<String>,
                 body: Bytes| async move {
                    operate(ws, sessions, token, body, true).await
                },
            ),
        )
        .route(
            "/api/volumes/{token}",
            post(
                |State(ws): State<App>,
                 Extension(sessions): Extension<Arc<Sessions>>,
                 Param(token): Param<String>,
                 body: Bytes| async move {
                    operate(ws, sessions, token, body, false).await
                },
            )
            .delete(cancel),
        )
        .layer(Extension(Arc::new(Sessions::default())))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::workspace::DATA;
    use tempfile::TempDir;

    async fn selected_file() -> (TempDir, App, Arc<Sessions>, String) {
        let root = tempfile::tempdir().unwrap();
        let ws = Workspace::open(root.path().to_owned(), root.path().join("no-python"))
            .await
            .unwrap();
        let path = ws.root.join("inbox").join("cube.npy");
        std::fs::write(&path, b"abc").unwrap();
        let source = LocalSource::open(&ws.inbox_path("cube.npy").await.unwrap())
            .await
            .unwrap();
        let sessions = Arc::new(Sessions::default());
        let slot = sessions.files.reserve().unwrap();
        let token = sessions
            .files
            .insert(
                Selected {
                    source,
                    preview: None,
                    temporary: None,
                },
                slot,
            )
            .await;
        (root, Arc::new(ws), sessions, token)
    }

    #[tokio::test]
    async fn delete_interrupts_active_snapshot_and_blocks_a_late_publish() {
        let (root, ws, sessions, token) = selected_file().await;
        let (mut active, mut cancelled) = sessions.files.acquire(&token).await.unwrap();
        let snapshot = ws.snapshot(&active.source.name).unwrap();
        active.temporary = Some(snapshot.directory().to_owned());
        std::fs::write(snapshot.directory().join("input.npy"), b"partial").unwrap();
        let conflict = operate(
            ws.clone(),
            sessions.clone(),
            token.clone(),
            Bytes::from_static(br#"{"slice":{"axis":0,"index":0}}"#),
            true,
        )
        .await
        .unwrap_err();
        assert_eq!(conflict.0, StatusCode::CONFLICT);
        let (status, late) = tokio::join!(
            biased;
            cancel(Extension(sessions.clone()), Param(token.clone())),
            async {
                assert!(cancelled.changed().await.is_err());
                let late = sessions.files.finish(&token, true, || -> Result<()> {
                    panic!("cancelled token reached publication");
                }).await;
                drop(snapshot);
                drop(active);
                late
            },
        );
        assert_eq!(status.unwrap(), StatusCode::NO_CONTENT);
        assert_eq!(late.unwrap_err().0, StatusCode::NOT_FOUND);
        assert!(ws.list(DATA).await.unwrap().is_empty());
        assert_eq!(root.path().join("tmp").read_dir().unwrap().count(), 0);
        assert_eq!(
            std::fs::read(root.path().join("inbox/cube.npy")).unwrap(),
            b"abc"
        );
    }

    #[tokio::test]
    async fn delete_never_acknowledges_an_outstanding_snapshot() {
        let (_root, ws, sessions, token) = selected_file().await;
        let (mut selected, _) = sessions.files.acquire(&token).await.unwrap();
        let snapshot = ws.snapshot(&selected.source.name).unwrap();
        selected.temporary = Some(snapshot.directory().to_owned());
        drop(selected);
        let err = cancel(Extension(sessions), Param(token)).await.unwrap_err();
        assert_eq!(err.0, StatusCode::SERVICE_UNAVAILABLE);
    }

    #[tokio::test]
    async fn local_expiry_wakes_active_reader_and_refuses_stale_preview() {
        let (_root, _ws, sessions, token) = selected_file().await;
        let (_active, mut cancelled) = sessions.files.acquire(&token).await.unwrap();
        tokio::time::pause();
        tokio::time::advance(LIFETIME + Duration::from_secs(1)).await;
        assert!(cancelled.changed().await.is_err());
        let stale = sessions
            .files
            .finish(&token, false, || Ok(()))
            .await
            .unwrap_err();
        assert_eq!(stale.0, StatusCode::NOT_FOUND);
    }
}
