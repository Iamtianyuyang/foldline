//! Rendering requests and publication of complete exports.
use super::*;

impl Workspace {
    pub(crate) async fn prepare<'a>(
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
