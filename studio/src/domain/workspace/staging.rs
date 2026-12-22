//! Private staging directories and byte-level upload validation.
use super::{COPY_BUFFER, Options, UPLOAD_LIMIT, leaf, local_name};
use crate::error::{Error, Result, ensure};
use axum::http::StatusCode;
use serde_json::Value;
use std::{
    io,
    path::{Path, PathBuf},
    time::{Duration, SystemTime},
};
use tempfile::TempDir;
use tokio::time::timeout;
use tokio::{
    fs,
    io::{AsyncRead, AsyncReadExt, AsyncWriteExt, BufWriter},
};

pub(crate) struct Staged {
    pub(crate) dir: TempDir,
    pub(crate) name: String,
    pub(crate) ext: String,
}

impl Staged {
    pub(crate) fn directory(&self) -> &Path {
        self.dir.path()
    }

    pub(crate) fn path(&self) -> PathBuf {
        self.dir.path().join(format!("input.{}", self.ext))
    }
}

/// A complete, unpublished record borrows its staging directory. Dropping either
/// before commit cannot expose an incomplete data record.
pub(crate) struct Prepared<'a> {
    pub(crate) file: &'a Staged,
    pub(crate) target: PathBuf,
    pub(crate) record: Value,
}

impl Prepared<'_> {
    pub(crate) fn commit(self) -> Result<Value> {
        std::fs::rename(self.file.directory(), self.target)?;
        Ok(self.record)
    }
}

// Windows Python launchers can exit before the interpreter releases its memory map.
// Retry only the private staged file. TempDir otherwise silently ignores sharing errors.
#[cfg(windows)]
impl Drop for Staged {
    fn drop(&mut self) {
        let path = self.path();
        let remove = || match std::fs::remove_file(&path) {
            Err(e) if e.kind() != io::ErrorKind::NotFound => Err(e),
            _ => Ok(()),
        };
        if remove().is_err() {
            crate::blocking_cleanup(|| {
                for ms in [5, 15, 40, 80, 160, 320, 640] {
                    std::thread::sleep(Duration::from_millis(ms));
                    if remove().is_ok() {
                        return;
                    }
                }
                eprintln!("导入临时文件仍被占用，请检查工作区 tmp 目录");
            });
        }
    }
}

pub(crate) fn cleanup_busy() -> Error {
    Error(
        StatusCode::SERVICE_UNAVAILABLE,
        "操作已取消，临时文件仍在释放".into(),
    )
}

pub(crate) async fn verify_removed(path: &Path) -> Result<()> {
    if fs::try_exists(path).await? {
        return Err(cleanup_busy());
    }
    Ok(())
}

pub(crate) fn expired() -> Error {
    Error(
        StatusCode::NOT_FOUND,
        "待选文件已失效，请重新选择文件".into(),
    )
}

pub(crate) fn extension(name: &str) -> Result<String> {
    leaf(name)?;
    Ok(name
        .rsplit_once('.')
        .map(|(_, e)| e)
        .unwrap_or("")
        .to_ascii_lowercase())
}

pub(crate) fn check_length(size: u64) -> Result<()> {
    if size > UPLOAD_LIMIT {
        return Err(Error(
            StatusCode::PAYLOAD_TOO_LARGE,
            "文件超过 1 GiB，三维体请从本机选择切片".into(),
        ));
    }
    ensure(size > 0, "不能导入空文件")
}

pub(crate) async fn copy_upload(
    mut source: impl AsyncRead + Unpin,
    path: &Path,
    expected: Option<u64>,
) -> Result<()> {
    let mut output = BufWriter::with_capacity(COPY_BUFFER, fs::File::create(path).await?);
    let mut buffer = vec![0; COPY_BUFFER];
    let mut size = 0;
    let interrupted = || {
        Error(
            StatusCode::BAD_REQUEST,
            "文件传输中断或长度已改变，请重试".into(),
        )
    };
    loop {
        let n = timeout(Duration::from_secs(60), source.read(&mut buffer))
            .await
            .map_err(|_| {
                Error(
                    StatusCode::REQUEST_TIMEOUT,
                    "等待文件数据超时，请重试".into(),
                )
            })?
            .map_err(|_| interrupted())?;
        if n == 0 {
            break;
        }
        size += n as u64;
        // The count is authoritative, including chunked bodies without a declared size.
        check_length(size)?;
        if expected.is_some_and(|bytes| size > bytes) {
            return Err(interrupted());
        }
        output.write_all(&buffer[..n]).await?;
    }
    if expected.is_some_and(|bytes| bytes != size) {
        return Err(interrupted());
    }
    check_length(size)?;
    output.flush().await?;
    Ok(())
}

pub(crate) struct LocalSource {
    pub path: PathBuf,
    pub name: String,
    pub size: u64,
    pub(crate) modified: SystemTime,
    canonical: PathBuf,
}

impl LocalSource {
    pub(crate) async fn open(path: &Path) -> Result<Self> {
        let name = local_name(path)?.to_owned();
        let path = std::path::absolute(path)?;
        let meta = fs::symlink_metadata(&path).await?;
        ensure(meta.is_file() && meta.len() > 0, "请选择非空的普通文件")?;
        Ok(Self {
            name,
            size: meta.len(),
            modified: meta.modified()?,
            canonical: fs::canonicalize(&path).await?,
            path,
        })
    }

    pub(crate) fn verify(&self) -> Result<()> {
        let current = std::fs::symlink_metadata(&self.path)?;
        ensure(
            current.is_file()
                && self.size == current.len()
                && self.modified == current.modified()?
                && self.canonical == std::fs::canonicalize(&self.path)?,
            "原文件已改变，请重新选择",
        )
    }

    pub(crate) fn validate_slice(&self, options: &Options) -> Result<()> {
        options.validate(&extension(&self.name)?)?;
        ensure(options.slice.is_some(), "请指定切片轴和索引")
    }
}
