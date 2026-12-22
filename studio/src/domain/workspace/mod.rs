//! Local workspace. Only private staging directories can contain partial reports.
mod formats;
mod import;
mod render;
mod selections;
mod staging;

pub(crate) use formats::local_name;
#[allow(unused_imports)]
pub use formats::{Import, Options, Slice, leaf};
pub(crate) use selections::Selections;
pub(crate) use staging::{
    LocalSource, Prepared, Staged, check_length, cleanup_busy, copy_upload, expired, extension,
    verify_removed,
};

use crate::domain::catalog::{Request, check_id, spec};
use crate::domain::engine::Engine;
use crate::error::{Error, Result, ensure};
use axum::http::StatusCode;
use base64::{Engine as _, prelude::BASE64_STANDARD};
use serde_json::{Value, json};
use std::{
    io,
    path::{Path, PathBuf},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tempfile::TempDir;
use tokio::{
    fs,
    sync::{Semaphore, SemaphorePermit},
};

pub const UPLOAD_LIMIT: u64 = 1024 * 1024 * 1024;
const MAX_VALUES: u64 = 64_000_000;
const COPY_BUFFER: usize = 256 * 1024;
pub(crate) const PROBE_LIFETIME: Duration = Duration::from_secs(600);
const KEY_FORMATS: &[&str] = &["npz", "mat", "h5", "hdf5", "nc", "nc4"];
const SEISMIC_FORMATS: &[&str] = &["sgy", "segy", "su"];
pub const DATA: &str = "data";
pub const EXPORTS: &str = "exports";
const FILES: &[&str] = &[
    "preview.png",
    "figure.png",
    "figure.pdf",
    "figure.svg",
    "metrics.csv",
    "profile.png",
    "profile.pdf",
    "profile.svg",
    "profile.csv",
    "residuals.png",
    "residuals.pdf",
    "residuals.svg",
    "manifest.json",
    "bundle.zip",
];

pub(crate) fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}
pub(crate) fn uid() -> String {
    uuid::Uuid::new_v4().simple().to_string()
}

pub struct Workspace {
    pub root: PathBuf,
    pub engine: Engine,
    pub python: PathBuf,
    imports: Semaphore,
    pub(crate) pending: Selections<Staged>,
}

impl Workspace {
    pub async fn open(root: PathBuf, python: PathBuf) -> Result<Self> {
        for dir in [DATA, EXPORTS, "inbox", "tmp", "cache"] {
            fs::create_dir_all(root.join(dir)).await?;
        }
        let root = std::path::absolute(root)?;
        let python = if python.is_file() {
            std::path::absolute(python)?
        } else {
            python
        };
        Ok(Self {
            engine: Engine::new(python.clone(), root.join("cache")),
            root,
            python,
            imports: Semaphore::new(2),
            pending: Selections::new(4, PROBE_LIFETIME),
        })
    }

    pub(crate) fn stage(&self) -> Result<TempDir> {
        Ok(TempDir::new_in(self.root.join("tmp"))?)
    }

    fn folder(&self, kind: &str, id: &str) -> Result<PathBuf> {
        check_id(id)?;
        Ok(self.root.join(kind).join(id))
    }

    pub async fn record(&self, kind: &str, id: &str) -> Result<Value> {
        let file = self.folder(kind, id)?.join("manifest.json");
        Ok(serde_json::from_slice(&fs::read(file).await?)?)
    }

    pub async fn file(&self, id: &str, name: &str) -> Result<PathBuf> {
        ensure(FILES.contains(&name), "无效文件名")?;
        let path = self.folder(EXPORTS, id)?.join(name);
        if !fs::symlink_metadata(&path).await?.is_file() {
            return Err(Error::missing());
        }
        Ok(path)
    }

    pub async fn remove(&self, kind: &str, id: &str) -> Result<()> {
        let dir = self.folder(kind, id)?;
        ensure(fs::symlink_metadata(&dir).await?.is_dir(), "无效目录")?;
        let trash = self.stage()?;
        fs::rename(&dir, trash.path().join(id)).await?;
        trash.close()?;
        Ok(())
    }

    pub async fn list(&self, kind: &str) -> Result<Vec<Value>> {
        let mut dir = fs::read_dir(self.root.join(kind)).await?;
        let mut items = vec![];
        while let Some(row) = dir.next_entry().await? {
            if !row.file_type().await?.is_dir() {
                continue;
            }
            let id = row.file_name().to_string_lossy().to_string();
            match self.record(kind, &id).await {
                Ok(mut record) => {
                    if kind == EXPORTS {
                        record["report"] = json!({"files":record["report"]["files"],"warnings":record["report"]["warnings"]});
                    }
                    items.push(record);
                }
                // Concurrent removal cannot corrupt other entries.
                Err(e) => eprintln!("skipped unreadable manifest {id}: {e}"),
            }
        }
        items
            .sort_unstable_by_key(|r| std::cmp::Reverse(r["created"].as_u64().unwrap_or_default()));
        Ok(items)
    }

    pub(crate) fn import_slot(&self) -> Result<SemaphorePermit<'_>> {
        self.imports.try_acquire().map_err(|_| {
            Error(
                StatusCode::TOO_MANY_REQUESTS,
                "已有两个文件正在导入，请稍后重试".into(),
            )
        })
    }
}

impl Workspace {
    pub async fn example(&self, key: &str, index: usize) -> Result<(String, Vec<u8>)> {
        spec(key)?;
        let tmp = self.stage()?;
        let result = self
            .engine
            .call(json!({"op":"example","folder":tmp.path(),"figure":key}))
            .await?;
        let filename = result["files"]
            .get(index)
            .and_then(Value::as_str)
            .ok_or_else(Error::missing)?;
        leaf(filename)?;
        Ok((
            filename.to_string(),
            fs::read(tmp.path().join(filename)).await?,
        ))
    }
}

fn archive(stage: TempDir) -> Result<TempDir> {
    use std::fs::File;
    use zip::{ZipWriter, write::SimpleFileOptions};
    let dir = stage.path();
    let mut zip = ZipWriter::new(File::create(dir.join("bundle.zip"))?);
    for name in &FILES[..FILES.len() - 1] {
        let path = dir.join(name);
        if path.is_file() {
            zip.start_file(*name, SimpleFileOptions::default())
                .map_err(io::Error::other)?;
            io::copy(&mut File::open(path)?, &mut zip)?;
        }
    }
    zip.finish().map_err(io::Error::other)?.sync_all()?;
    Ok(stage)
}
