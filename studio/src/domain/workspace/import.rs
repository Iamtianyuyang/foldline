//! Uploads, local probes and their publication into the workspace.
use super::*;
use tokio::io::AsyncRead;
use tokio::time::timeout;

impl Workspace {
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
}
