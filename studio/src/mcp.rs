//! Local stdio server. All tools dispatch to the same workspace as the web UI.
use crate::{
    domain::{
        catalog::{self, Request},
        volume::probe_file,
        workspace::{DATA, EXPORTS, Options, Workspace},
    },
    error::Result as StudioResult,
};
use rmcp::{
    ServerHandler, ServiceExt,
    handler::server::wrapper::Parameters,
    model::{CallToolResult, ContentBlock, Implementation, ServerCapabilities, ServerConfig},
    tool, tool_handler, tool_router,
};
use schemars::JsonSchema;
use serde::Deserialize;
use serde_json::{Value, json};
use std::sync::Arc;

#[derive(Deserialize, JsonSchema)]
struct Search {
    /// Optional English or Chinese topic, quantity, or figure ID.
    query: Option<String>,
}
#[derive(Deserialize, JsonSchema)]
struct Figure {
    figure: String,
}
#[derive(Deserialize, JsonSchema)]
struct Import {
    /// Bare file name under the workspace inbox directory.
    name: String,
    options: Option<Options>,
}
#[derive(Deserialize, JsonSchema)]
#[serde(deny_unknown_fields)]
struct Probe {
    /// Bare file name under the workspace inbox directory.
    name: String,
}
#[derive(Deserialize, JsonSchema)]
struct Id {
    id: String,
}

struct Server(Arc<Workspace>);

fn result(r: StudioResult<Value>) -> CallToolResult {
    match r {
        Err(err) => CallToolResult::error(vec![ContentBlock::text(err.to_string())]),
        Ok(mut data) => {
            let image = data.as_object_mut().and_then(|obj| obj.remove("image"));
            let profile = data
                .as_object_mut()
                .and_then(|obj| obj.remove("profile_image"));
            let residual = data
                .as_object_mut()
                .and_then(|obj| obj.remove("residual_image"));
            let mut reply = CallToolResult::structured(data);
            for encoded in [image, profile, residual]
                .into_iter()
                .flatten()
                .filter_map(|v| v.as_str().map(String::from))
            {
                reply
                    .content
                    .push(ContentBlock::image(encoded, "image/png"));
            }
            reply
        }
    }
}

#[tool_handler]
impl ServerHandler for Server {
    fn get_info(&self) -> ServerConfig {
        // The default identifies the SDK. Keep the public patch number's leading zeros.
        let identity = Implementation::new(env!("CARGO_PKG_NAME"), crate::release_version())
            .with_title("层迹 Foldline");
        ServerConfig::new(ServerCapabilities::builder().enable_tools().build())
            .with_server_info(identity)
    }
}

#[tool_router]
impl Server {
    #[tool(
        description = "Find executable geophysical publication figure types by research topic. Use describe_figure before supplying data."
    )]
    fn list_figures(&self, Parameters(query): Parameters<Search>) -> CallToolResult {
        let figures: Vec<_> = catalog::search(query.query.as_deref().unwrap_or(""))
            .iter()
            .map(|s| json!({"id":s.id,"name":s.name,"en":s.en,"group":s.group,"layout":s.layout}))
            .collect();
        result(Ok(json!({"total":figures.len(),"figures":figures})))
    }
    #[tool(
        description = "Get units, input columns, calculation notes, compatible palettes and a runnable synthetic example."
    )]
    fn describe_figure(&self, Parameters(r): Parameters<Figure>) -> CallToolResult {
        result(catalog::spec(&r.figure).map(|s| {
            json!({"spec":s,"demo":Request::demo(&s.id).resolve().unwrap(),
            "diverging":catalog::DIVERGING,"sequential":catalog::SEQUENTIAL})
        }))
    }
    #[tool(
        description = "Get workspace inbox path and inspected dataset IDs, sizes and sampling metadata."
    )]
    async fn list_datasets(&self) -> CallToolResult {
        result(
            self.0
                .list(DATA)
                .await
                .map(|rows| json!({"inbox":self.0.root.join("inbox"),"datasets":rows})),
        )
    }
    #[tool(
        description = "Inspect a file in the workspace inbox before importing. List array keys and shapes, sheet names or seismic trace and sample counts. No dataset is saved."
    )]
    async fn probe_dataset(&self, Parameters(input): Parameters<Probe>) -> CallToolResult {
        result(
            async {
                let path = self.0.inbox_path(&input.name).await?;
                probe_file(&self.0, &path).await
            }
            .await,
        )
    }
    #[tool(
        description = "Import an inbox file up to 1 GiB or select one 2D slice of a larger local volume. Use probe_dataset for keys, sheets or seismic dimensions. BIN and binary DAT require shape, dtype, endianness and order. SEG-Y/SU slices require shape [lines,traces per line,samples]. Slice axis and index start at zero. Only the selected plane is copied."
    )]
    async fn import_dataset(&self, Parameters(input): Parameters<Import>) -> CallToolResult {
        result(
            self.0
                .import_inbox(input.name, input.options.unwrap_or_default())
                .await,
        )
    }
    #[tool(
        description = "Inspect a previously imported dataset by ID. Returns SHA-256, shape, value range and file metadata."
    )]
    async fn inspect_dataset(&self, Parameters(input): Parameters<Id>) -> CallToolResult {
        result(self.0.record(DATA, &input.id).await)
    }
    #[tool(
        description = "Render a PNG preview with scientific checks and numeric comparison metrics, without saving an export."
    )]
    async fn preview_figure(&self, Parameters(request): Parameters<Request>) -> CallToolResult {
        result(self.0.render(request, false).await)
    }
    #[tool(
        description = "Render and review a publication figure. Write PNG, PDF, optional SVG, manifest and ZIP to a new workspace export. Uses synthetic data only for source=demo."
    )]
    async fn render_figure(&self, Parameters(request): Parameters<Request>) -> CallToolResult {
        result(self.0.render(request, true).await.map(|mut record| {
            record["directory"] = json!(
                self.0
                    .root
                    .join(EXPORTS)
                    .join(record["id"].as_str().unwrap())
            );
            record
        }))
    }
    #[tool(
        description = "Get the resolved settings, input provenance, scientific review and file list of an export by ID."
    )]
    async fn get_export(&self, Parameters(input): Parameters<Id>) -> CallToolResult {
        result(self.0.record(EXPORTS, &input.id).await)
    }
}

pub async fn run(workspace: Arc<Workspace>) -> std::result::Result<(), Box<dyn std::error::Error>> {
    Server(workspace)
        .serve(rmcp::transport::stdio())
        .await?
        .waiting()
        .await?;
    Ok(())
}
