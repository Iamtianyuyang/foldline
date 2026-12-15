//! Local workspace. Only private staging directories can contain partial reports.
use crate::catalog::{Request, check_id, spec};
use crate::engine::Engine;
use crate::error::{Error, Result, ensure};
use base64::{Engine as _, prelude::BASE64_STANDARD};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    io,
    path::PathBuf,
    time::{SystemTime, UNIX_EPOCH},
};
use tempfile::TempDir;
use tokio::fs;

pub const UPLOAD_LIMIT: usize = 32 * 1024 * 1024;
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

#[derive(Debug, Clone, Serialize, Deserialize, JsonSchema, Default)]
#[serde(deny_unknown_fields)]
pub struct Options {
    /// CSV contains a header line.
    pub header: Option<bool>,
    /// BIN dimensions in file order, 1 or 2 positive integers.
    pub shape: Option<Vec<u32>>,
    /// BIN numeric type such as float32, float64, int16 or int32.
    pub dtype: Option<String>,
    /// BIN little or big.
    pub endianness: Option<String>,
    /// BIN C or F.
    pub order: Option<String>,
    /// BIN bytes to skip.
    pub offset: Option<u32>,
    /// SEG-Y / SU little or big, omit to use segyio default.
    pub endian: Option<String>,
}
impl Options {
    fn fields(&self) -> Value {
        let mut data = json!(self);
        data.as_object_mut().unwrap().retain(|_, v| !v.is_null());
        data
    }
    pub fn validate(&self, ext: &str) -> Result<()> {
        let keys = self.fields();
        let allowed: &[&str] = match ext {
            "bin" => &["dtype", "shape", "endianness", "order", "offset"],
            "csv" => &["header"],
            "npy" => &[],
            "segy" | "sgy" | "su" => &["endian"],
            _ => return Err(Error::invalid("仅支持 NPY、CSV、BIN、SEG-Y 或 SU 文件")),
        };
        ensure(
            keys.as_object()
                .unwrap()
                .keys()
                .all(|k| allowed.contains(&k.as_str())),
            "文件参数与格式不匹配",
        )?;
        if ext == "bin" {
            let shape = self.shape.as_deref().unwrap_or_default();
            ensure(
                (1..=2).contains(&shape.len())
                    && shape.iter().all(|n| (1..=8_000_000).contains(n))
                    && shape.iter().map(|x| *x as u64).product::<u64>() <= 8_000_000,
                "BIN 需要明确的正整数维度，总数不超过 800 万",
            )?;
            ensure(
                matches!(
                    self.dtype.as_deref(),
                    Some("float32" | "float64" | "int16" | "int32" | "uint16" | "uint8")
                ) && matches!(self.endianness.as_deref(), Some("little" | "big"))
                    && matches!(self.order.as_deref(), Some("C" | "F")),
                "BIN 请指定数据类型、端序和内存顺序",
            )?;
        }
        ensure(
            matches!(self.endian.as_deref(), None | Some("little" | "big")),
            "地震文件端序应为 little 或 big",
        )
    }
}
pub struct Workspace {
    pub root: PathBuf,
    pub engine: Engine,
    pub python: PathBuf,
}

pub fn leaf(name: &str) -> Result<()> {
    ensure(
        name.chars().count() <= 180
            && !name.is_empty()
            && !name.starts_with('.')
            && !name.contains(['/', '\\', ':', '*', '?', '"', '<', '>', '|'])
            && !name.chars().any(char::is_control)
            && name.trim() == name,
        "请使用单独的文件名，不包含目录或特殊字符",
    )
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
    pub async fn import_inbox(&self, name: String, options: Options) -> Result<Value> {
        leaf(&name)?;
        let path = self.root.join("inbox").join(&name);
        let meta = fs::symlink_metadata(&path).await?;
        ensure(
            meta.is_file() && meta.len() <= UPLOAD_LIMIT as u64,
            "仅允许 inbox 中不超过 32 MiB 的普通文件",
        )?;
        ensure(
            fs::canonicalize(&path).await?.parent()
                == Some(fs::canonicalize(self.root.join("inbox")).await?.as_path()),
            "文件必须在 inbox 内",
        )?;
        self.upload(name, options, &fs::read(path).await?).await
    }
    pub async fn upload(&self, name: String, options: Options, bytes: &[u8]) -> Result<Value> {
        leaf(&name)?;
        ensure(
            (1..=UPLOAD_LIMIT).contains(&bytes.len()),
            "文件为空或超过 32 MiB",
        )?;
        let ext = name
            .rsplit_once('.')
            .map(|(_, e)| e)
            .unwrap_or("")
            .to_ascii_lowercase();
        options.validate(&ext)?;
        let id = uid();
        let stage = self.stage()?;
        let input = format!("input.{ext}");
        let path = stage.path().join(&input);
        fs::write(&path, bytes).await?;
        let opts = options.fields();
        let mut rec = self
            .engine
            .call(json!({"op":"inspect","path":path,"options":opts}))
            .await?;
        rec.as_object_mut().unwrap().extend(
            json!({"id":id,"name":name,"input":input,
            "created":now(),"options":opts})
            .as_object()
            .unwrap()
            .clone(),
        );
        fs::write(
            stage.path().join("manifest.json"),
            serde_json::to_vec_pretty(&rec)?,
        )
        .await?;
        fs::rename(stage.path(), self.folder(DATA, &id)?).await?;
        Ok(rec)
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
