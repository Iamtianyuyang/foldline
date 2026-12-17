//! Local workspace. Only private staging directories can contain partial reports.
use crate::catalog::{Request, check_id, spec};
use crate::engine::Engine;
use crate::error::{Error, Result, ensure};
use axum::http::StatusCode;
use base64::{Engine as _, prelude::BASE64_STANDARD};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    collections::HashMap,
    io,
    path::{Path, PathBuf},
    sync::Arc,
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tempfile::TempDir;
use tokio::{
    fs,
    io::{AsyncRead, AsyncReadExt, AsyncWriteExt, BufWriter},
    sync::{Mutex, OwnedMutexGuard, OwnedSemaphorePermit, Semaphore, SemaphorePermit, watch},
    time::{Instant, sleep_until, timeout},
};

pub const UPLOAD_LIMIT: u64 = 1024 * 1024 * 1024;
const MAX_VALUES: u64 = 64_000_000;
const COPY_BUFFER: usize = 256 * 1024;
const PROBE_LIFETIME: Duration = Duration::from_secs(600);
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
fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}
fn uid() -> String {
    uuid::Uuid::new_v4().simple().to_string()
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Slice {
    /// Zero-based storage axis, 0 to 2.
    pub axis: u8,
    /// Zero-based sample along the selected axis.
    pub index: u64,
    /// Swap the two remaining axes. SEG-Y and SU use fixed physical ordering.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub transpose: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Default)]
#[serde(deny_unknown_fields)]
pub struct Options {
    /// CSV, TSV, TXT, text DAT, XYZ or XLSX contains a header row.
    pub header: Option<bool>,
    /// NPZ/MAT variable, HDF5 dataset path or NetCDF variable name.
    pub key: Option<String>,
    /// XLSX worksheet name.
    pub sheet: Option<String>,
    /// TXT, text DAT or XYZ separator: auto, whitespace, comma, tab or semicolon.
    pub delimiter: Option<String>,
    /// Read only a plane from a 3D NPY, BIN, DAT, HDF5, NetCDF, MAT, SEG-Y or SU file.
    pub slice: Option<Slice>,
    /// BIN or binary DAT dimensions in storage order. For 3D SEG-Y/SU use [line,trace,time].
    pub shape: Option<Vec<u32>>,
    /// BIN or binary DAT numeric type: float32, float64, int16, int32, uint16 or uint8.
    pub dtype: Option<String>,
    /// BIN little or big.
    pub endianness: Option<String>,
    /// BIN C or F.
    pub order: Option<String>,
    /// BIN bytes to skip.
    pub offset: Option<u32>,
    /// SEG-Y / SU little or big. Omit to detect from the file when unambiguous.
    pub endian: Option<String>,
}
impl Options {
    pub(crate) fn fields(&self) -> Value {
        let mut data = json!(self);
        data.as_object_mut().unwrap().retain(|_, v| !v.is_null());
        data
    }
    pub fn validate(&self, ext: &str) -> Result<()> {
        let keys = self.fields();
        let binary = ext == "bin" || (ext == "dat" && self.shape.is_some());
        let seismic = SEISMIC_FORMATS.contains(&ext);
        let allowed: &[&str] = match ext {
            _ if binary => &["dtype", "shape", "endianness", "order", "offset", "slice"],
            "csv" | "tsv" => &["header"],
            "txt" | "dat" | "xyz" => &["header", "delimiter"],
            "xlsx" => &["header", "sheet"],
            "npy" => &["slice"],
            "npz" => &["key"],
            _ if KEY_FORMATS.contains(&ext) => &["key", "slice"],
            _ if seismic => &["endian", "shape", "slice"],
            _ => return Err(Error::invalid("不支持此文件格式，请核对扩展名")),
        };
        ensure(
            keys.as_object()
                .unwrap()
                .keys()
                .all(|k| allowed.contains(&k.as_str())),
            "文件参数与格式不匹配",
        )?;
        for name in [&self.key, &self.sheet].into_iter().flatten() {
            ensure(
                !name.trim().is_empty() && !name.chars().any(char::is_control),
                "变量名或工作表名为空或含有控制字符",
            )?;
        }
        ensure(
            matches!(
                self.delimiter.as_deref(),
                None | Some("auto" | "whitespace" | "comma" | "tab" | "semicolon")
            ),
            "文本分隔符应为 auto、whitespace、comma、tab 或 semicolon",
        )?;
        if let Some(slice) = &self.slice {
            ensure(slice.axis <= 2, "切片轴应为 0、1 或 2")?;
            ensure(
                !seismic || !slice.transpose,
                "SEG-Y 和 SU 切片采用固定轴序，不支持转置",
            )?;
        }
        if binary || (seismic && (self.shape.is_some() || self.slice.is_some())) {
            let shape = self.shape.as_deref().unwrap_or_default();
            ensure(!shape.contains(&0), "维度必须为正整数")?;
            let skip = if let Some(slice) = &self.slice {
                let axis = slice.axis as usize;
                ensure(shape.len() == 3, "请指定三维体的完整 shape")?;
                ensure(slice.index < u64::from(shape[axis]), "切片索引超出范围")?;
                Some(axis)
            } else {
                ensure(
                    binary && (1..=2).contains(&shape.len()),
                    "请指定一维或二维 shape，三维数据需选择切片",
                )?;
                None
            };
            let count = shape
                .iter()
                .enumerate()
                .filter(|(i, _)| Some(*i) != skip)
                .map(|(_, &length)| u64::from(length))
                .product::<u64>();
            ensure(count <= MAX_VALUES, "单份数组或切片最多 6400 万个值")?;
        }
        if binary {
            ensure(
                matches!(
                    self.dtype.as_deref(),
                    Some("float32" | "float64" | "int16" | "int32" | "uint16" | "uint8")
                ) && matches!(self.endianness.as_deref(), Some("little" | "big"))
                    && matches!(self.order.as_deref(), Some("C" | "F")),
                "BIN 或二进制 DAT 请指定数据类型、端序和内存顺序",
            )?;
        }
        ensure(
            matches!(self.endian.as_deref(), None | Some("little" | "big")),
            "地震文件端序应为 little 或 big",
        )
    }
}
pub enum Import<'a> {
    Direct(&'a Options),
    Probe,
}

pub(crate) struct Staged {
    dir: TempDir,
    name: String,
    ext: String,
}

impl Staged {
    pub(crate) fn directory(&self) -> &Path {
        self.dir.path()
    }

    fn path(&self) -> PathBuf {
        self.dir.path().join(format!("input.{}", self.ext))
    }
}

/// A complete, unpublished record borrows its staging directory. Dropping either
/// before commit cannot expose an incomplete data record.
pub(crate) struct Prepared<'a> {
    file: &'a Staged,
    target: PathBuf,
    record: Value,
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

struct Pending<T> {
    file: Arc<Mutex<T>>,
    expires: Instant,
    // Removing this entry wakes both the expiry timer and any in-flight confirmation.
    removed: watch::Sender<()>,
    _slot: OwnedSemaphorePermit,
}

// Uploads and local selections have separate namespaces, capacities and lifetimes.
// A single registry owns the cancellation / publication ordering for both workflows.
pub(crate) struct Selections<T> {
    entries: Arc<Mutex<HashMap<String, Pending<T>>>>,
    slots: Arc<Semaphore>,
    lifetime: Duration,
}

impl<T: Send + 'static> Selections<T> {
    pub(crate) fn new(capacity: usize, lifetime: Duration) -> Self {
        Self {
            entries: Arc::default(),
            slots: Arc::new(Semaphore::new(capacity)),
            lifetime,
        }
    }

    pub(crate) fn reserve(&self) -> Result<OwnedSemaphorePermit> {
        self.slots.clone().try_acquire_owned().map_err(|_| {
            Error(
                StatusCode::TOO_MANY_REQUESTS,
                "待选文件已满，请先确认或取消一个文件".into(),
            )
        })
    }

    pub(crate) async fn insert(&self, file: T, slot: OwnedSemaphorePermit) -> String {
        let token = uid();
        let expires = Instant::now() + self.lifetime;
        let (removed, mut cancelled) = watch::channel(());
        self.entries.lock().await.insert(
            token.clone(),
            Pending {
                file: Arc::new(Mutex::new(file)),
                expires,
                removed,
                _slot: slot,
            },
        );
        // A timer must not keep the workspace or temporary files alive after shutdown.
        let entries = Arc::downgrade(&self.entries);
        let key = token.clone();
        tokio::spawn(async move {
            tokio::select! {
                _ = cancelled.changed() => {}
                _ = sleep_until(expires) => {
                    if let Some(entries) = entries.upgrade() {
                        let expired = entries.lock().await.remove(&key);
                        drop(expired);
                    }
                }
            }
        });
        token
    }

    pub(crate) async fn acquire(
        &self,
        token: &str,
    ) -> Result<(OwnedMutexGuard<T>, watch::Receiver<()>)> {
        check_id(token)?;
        let entries = self.entries.lock().await;
        let entry = entries
            .get(token)
            .filter(|p| p.expires > Instant::now())
            .ok_or_else(expired)?;
        let file = entry
            .file
            .clone()
            .try_lock_owned()
            .map_err(|_| Error(StatusCode::CONFLICT, "该文件正在读取，请勿重复提交".into()))?;
        Ok((file, entry.removed.subscribe()))
    }

    pub(crate) async fn cancel(&self, token: &str) -> Result<OwnedMutexGuard<T>> {
        check_id(token)?;
        let entry = self
            .entries
            .lock()
            .await
            .remove(token)
            .ok_or_else(expired)?;
        // Wake any pending request, then wait outside the registry lock for its cleanup.
        drop(entry.removed);
        timeout(Duration::from_secs(3), entry.file.lock_owned())
            .await
            .map_err(|_| cleanup_busy())
    }

    // No await between checking the live token, running the final operation (a source
    // check and/or a same-volume rename), and consuming a successful import.
    pub(crate) async fn finish<R>(
        &self,
        token: &str,
        consume: bool,
        action: impl FnOnce() -> Result<R>,
    ) -> Result<R> {
        let mut entries = self.entries.lock().await;
        entries
            .get(token)
            .filter(|p| p.expires > Instant::now())
            .ok_or_else(expired)?;
        let result = action()?;
        if consume {
            entries.remove(token);
        }
        Ok(result)
    }
}

fn cleanup_busy() -> Error {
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

fn extension(name: &str) -> Result<String> {
    leaf(name)?;
    Ok(name
        .rsplit_once('.')
        .map(|(_, e)| e)
        .unwrap_or("")
        .to_ascii_lowercase())
}

fn check_length(size: u64) -> Result<()> {
    if size > UPLOAD_LIMIT {
        return Err(Error(
            StatusCode::PAYLOAD_TOO_LARGE,
            "文件超过 1 GiB，三维体请从本机选择切片".into(),
        ));
    }
    ensure(size > 0, "不能导入空文件")
}

async fn copy_upload(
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

pub struct Workspace {
    pub root: PathBuf,
    pub engine: Engine,
    pub python: PathBuf,
    imports: Semaphore,
    pending: Selections<Staged>,
}

fn reserved_name(name: &str) -> bool {
    let base = name
        .split('.')
        .next()
        .unwrap_or_default()
        .trim_end()
        .to_ascii_uppercase();
    matches!(
        base.as_str(),
        "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$" | "CLOCK$"
    ) || base
        .strip_prefix("COM")
        .or_else(|| base.strip_prefix("LPT"))
        .is_some_and(|n| {
            matches!(
                n,
                "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "¹" | "²" | "³"
            )
        })
}

pub fn leaf(name: &str) -> Result<()> {
    ensure(
        name.chars().count() <= 180
            && !name.is_empty()
            && !name.starts_with('.')
            && !name.ends_with('.')
            && !reserved_name(name)
            && !name.contains(['/', '\\', ':', '*', '?', '"', '<', '>', '|'])
            && !name.chars().any(char::is_control)
            && name.trim() == name,
        "请使用单独的文件名，不包含目录、特殊字符或保留设备名",
    )
}

fn local_name(path: &Path) -> Result<&str> {
    #[cfg(windows)]
    for part in path.components() {
        use std::path::{Component, Prefix};
        match part {
            Component::Prefix(p)
                if matches!(p.kind(), Prefix::DeviceNS(_) | Prefix::Verbatim(_)) =>
            {
                return Err(Error::invalid("不能读取设备路径"));
            }
            Component::Normal(part) => {
                let text = part.to_string_lossy();
                ensure(
                    !text.contains(':') && !reserved_name(&text),
                    "不能读取设备名或备用数据流",
                )?;
            }
            _ => {}
        }
    }
    let name = path
        .file_name()
        .and_then(|n| n.to_str())
        .ok_or_else(Error::missing)?;
    leaf(name)?;
    Ok(name)
}

pub(crate) struct LocalSource {
    pub path: PathBuf,
    pub name: String,
    pub size: u64,
    modified: SystemTime,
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
    fn stage(&self) -> Result<TempDir> {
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

    pub(crate) async fn inbox_dir(&self) -> Result<PathBuf> {
        const INVALID: &str = "请使用工作区内的普通 inbox 目录，不允许符号链接或目录联接";
        let inbox = self.root.join("inbox");
        ensure(fs::symlink_metadata(&inbox).await?.is_dir(), INVALID)?;
        let canonical = fs::canonicalize(&inbox).await?;
        ensure(
            canonical.parent() == Some(fs::canonicalize(&self.root).await?.as_path())
                && canonical
                    .file_name()
                    .is_some_and(|part| part.eq_ignore_ascii_case("inbox")),
            INVALID,
        )?;
        Ok(canonical)
    }

    pub async fn inbox_path(&self, name: &str) -> Result<PathBuf> {
        leaf(name)?;
        let inbox = self.inbox_dir().await?;
        let path = inbox.join(name);
        ensure(
            fs::symlink_metadata(&path).await?.is_file(),
            "仅允许 inbox 中的普通文件",
        )?;
        ensure(
            fs::canonicalize(&path).await?.parent() == Some(inbox.as_path()),
            "文件必须在 inbox 内",
        )?;
        Ok(path)
    }

    pub async fn import_inbox(&self, name: String, options: Options) -> Result<Value> {
        self.import_file(&self.inbox_path(&name).await?, options)
            .await
    }

    pub async fn import_file(&self, path: &Path, options: Options) -> Result<Value> {
        let name = local_name(path)?;
        if options.slice.is_some() {
            return self.import_slice(path, name, options).await;
        }
        let meta = fs::symlink_metadata(path).await?;
        ensure(meta.is_file(), "仅允许导入普通文件")?;
        check_length(meta.len())?;
        let file = fs::File::open(path).await?;
        self.upload(
            name.to_owned(),
            Import::Direct(&options),
            file,
            Some(meta.len()),
        )
        .await
    }

    pub async fn import_slice(&self, path: &Path, name: &str, options: Options) -> Result<Value> {
        let _slot = self.import_slot()?;
        let source = LocalSource::open(path).await?;
        ensure(source.name == name, "文件名不匹配")?;
        source.validate_slice(&options)?;
        let snapshot = self.snapshot(name)?;
        let ready = self
            .prepare_slice(&snapshot, &source.path, &options)
            .await?;
        source.verify()?;
        ready.commit()
    }

    pub async fn upload(
        &self,
        name: String,
        mode: Import<'_>,
        source: impl AsyncRead + Unpin,
        expected: Option<u64>,
    ) -> Result<Value> {
        let ext = extension(&name)?;
        if let Some(size) = expected {
            check_length(size)?;
        }
        let _slot = self.import_slot()?;
        // Constructing this future does no I/O until the mode-specific preflight passes.
        let receive = async {
            let file = Staged {
                dir: self.stage()?,
                name,
                ext: ext.clone(),
            };
            timeout(
                Duration::from_secs(1800),
                copy_upload(source, &file.path(), expected),
            )
            .await
            .map_err(|_| Error(StatusCode::REQUEST_TIMEOUT, "文件传输超时，请重试".into()))??;
            Ok::<_, Error>(file)
        };
        match mode {
            Import::Direct(options) => {
                options.validate(&ext)?;
                self.inspect(&receive.await?, options, None).await
            }
            Import::Probe => {
                let seismic = SEISMIC_FORMATS.contains(&ext.as_str());
                ensure(
                    seismic
                        || KEY_FORMATS.contains(&ext.as_str())
                        || matches!(ext.as_str(), "npy" | "xlsx"),
                    "此格式不支持探查，请直接指定导入参数",
                )?;
                let slot = self.pending.reserve()?;
                let file = receive.await?;
                let mut info = self
                    .engine
                    .call(json!({"op":"probe","path":file.path()}))
                    .await?;
                let choices = info["choices"]
                    .as_array()
                    .ok_or_else(|| Error::engine("未返回有效的候选列表"))?;
                ensure(seismic || !choices.is_empty(), "没有可导入的变量或工作表")?;
                info["token"] = json!(self.pending.insert(file, slot).await);
                Ok(info)
            }
        }
    }

    pub async fn cancel_probe(&self, token: &str) -> Result<()> {
        let file = self.pending.cancel(token).await?;
        let path = file.dir.path().to_owned();
        drop(file);
        verify_removed(&path).await
    }

    pub async fn confirm_probe(&self, token: &str, options: Options) -> Result<Value> {
        let (file, mut cancelled) = self.pending.acquire(token).await?;
        options.validate(&file.ext)?;
        let _slot = self.import_slot()?;
        tokio::select! {
            biased;
            _ = cancelled.changed() => Err(expired()),
            result = self.inspect(&file, &options, Some(token)) => result,
        }
    }

    async fn inspect(
        &self,
        file: &Staged,
        options: &Options,
        token: Option<&str>,
    ) -> Result<Value> {
        let snapshot;
        let ready = if options.slice.is_some() {
            snapshot = self.snapshot(&file.name)?;
            self.prepare_slice(&snapshot, &file.path(), options).await?
        } else {
            let opts = options.fields();
            let rec = self
                .engine
                .call(json!({"op":"inspect","path":file.path(),"options":opts}))
                .await?;
            self.prepare(file, opts, rec).await?
        };
        if let Some(token) = token {
            self.pending.finish(token, true, || ready.commit()).await
        } else {
            ready.commit()
        }
    }

    pub(crate) fn snapshot(&self, name: &str) -> Result<Staged> {
        Ok(Staged {
            dir: self.stage()?,
            name: name.to_owned(),
            ext: "npy".into(),
        })
    }

    pub(crate) async fn prepare_slice<'a>(
        &self,
        file: &'a Staged,
        path: &Path,
        options: &Options,
    ) -> Result<Prepared<'a>> {
        let rec = self
            .engine
            .call(json!({
                "op":"slice", "path":path, "options":options.fields(), "folder":file.dir.path()
            }))
            .await?;
        if !rec["volume"].is_object() {
            return Err(Error::engine("绘图引擎未返回切片来源信息"));
        }
        self.prepare(file, json!({}), rec).await
    }

    /// The user may have spent minutes choosing a plane. Recheck the private
    /// snapshot against the preview digest before exposing it to the workspace.
    pub(crate) async fn reuse_slice<'a>(
        &self,
        file: &'a Staged,
        record: Value,
    ) -> Result<Prepared<'a>> {
        let path = file.path();
        let meta = fs::symlink_metadata(&path).await?;
        ensure(
            fs::symlink_metadata(file.directory()).await?.is_dir()
                && meta.is_file()
                && record["size"].as_u64() == Some(meta.len()),
            "暂存的切片已改变，请重新预览",
        )?;
        let checked = self
            .engine
            .call(json!({"op":"inspect", "path":path, "options":{}}))
            .await?;
        ensure(
            checked["sha256"] == record["sha256"],
            "暂存的切片已改变，请重新预览",
        )?;
        self.prepare(file, json!({}), record).await
    }

    async fn prepare<'a>(
        &self,
        file: &'a Staged,
        options: Value,
        mut rec: Value,
    ) -> Result<Prepared<'a>> {
        let meta = fs::symlink_metadata(file.path()).await?;
        if !meta.is_file()
            || meta.len() == 0
            || meta.len() > UPLOAD_LIMIT
            || rec["size"].as_u64() != Some(meta.len())
            || !rec["sha256"]
                .as_str()
                .is_some_and(|hash| hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit()))
        {
            return Err(Error::engine("导入文件大小或校验信息异常"));
        }
        let id = uid();
        rec["id"] = json!(id);
        rec["name"] = json!(file.name);
        rec["input"] = json!(format!("input.{}", file.ext));
        rec["created"] = json!(now());
        rec["options"] = options;
        fs::write(
            file.dir.path().join("manifest.json"),
            serde_json::to_vec_pretty(&rec)?,
        )
        .await?;
        Ok(Prepared {
            file,
            target: self.folder(DATA, &id)?,
            record: rec,
        })
    }
    async fn inputs(&self, r: &Request) -> Result<Vec<Value>> {
        let mut inputs = vec![];
        for id in &r.datasets {
            let mut item = self.record(DATA, id).await?;
            let input = item["input"].as_str().ok_or_else(Error::missing)?;
            leaf(input)?;
            let path = self.folder(DATA, id)?.join(input);
            ensure(
                fs::symlink_metadata(&path).await?.is_file(),
                "无效的原始文件",
            )?;
            item["path"] = json!(path);
            inputs.push(item);
        }
        Ok(inputs)
    }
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
    pub async fn render(&self, request: Request, export: bool) -> Result<Value> {
        let r = request.resolve()?;
        let inputs = self.inputs(&r).await?;
        let stage = self.stage()?;
        let report = self
            .engine
            .call(json!({"op":if export{"render"}else{"preview"},
            "folder":stage.path(), "config":r,"inputs":inputs}))
            .await?;
        if !export {
            let data = fs::read(stage.path().join("preview.png")).await?;
            let mut preview =
                json!({"config":r,"report":report,"image":BASE64_STANDARD.encode(data)});
            if r.profile_at.is_some() {
                preview["profile_image"] = json!(
                    BASE64_STANDARD
                        .encode(fs::read(stage.path().join("profile-preview.png")).await?)
                );
            }
            if r.residuals.is_some() {
                preview["residual_image"] = json!(
                    BASE64_STANDARD
                        .encode(fs::read(stage.path().join("residuals-preview.png")).await?)
                );
            }
            return Ok(preview);
        }
        let id = uid();
        let mut record = json!({"id":id,"created":now(),"schema":1,"config":r,"report":report,
            "dataset_options":inputs.iter().map(|s|&s["options"]).collect::<Vec<_>>()});
        record["report"]["files"]
            .as_array_mut()
            .unwrap()
            .extend([json!("manifest.json"), json!("bundle.zip")]);
        fs::write(
            stage.path().join("manifest.json"),
            serde_json::to_vec_pretty(&record)?,
        )
        .await?;
        let stage = tokio::task::spawn_blocking(move || archive(stage))
            .await
            .map_err(|_| Error::engine("归档任务失败"))??;
        fs::rename(stage.path(), self.folder(EXPORTS, &id)?).await?;
        Ok(record)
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

#[cfg(test)]
mod pending_tests {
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
}
