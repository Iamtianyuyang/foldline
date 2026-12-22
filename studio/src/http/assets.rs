//! Embedded web assets and their download headers.
use crate::error::{Error, Result};
use axum::{
    http::header,
    response::{IntoResponse, Response},
};
use rust_embed::RustEmbed;

#[derive(RustEmbed)]
#[folder = "web/"]
struct Assets;

fn mime(name: &str) -> &'static str {
    match name.rsplit('.').next().unwrap_or_default() {
        "html" => "text/html; charset=utf-8",
        "js" => "text/javascript; charset=utf-8",
        "css" => "text/css; charset=utf-8",
        "svg" => "image/svg+xml",
        "png" => "image/png",
        "pdf" => "application/pdf",
        "json" => "application/json",
        "csv" => "text/csv; charset=utf-8",
        "webp" => "image/webp",
        "zip" => "application/zip",
        "woff2" => "font/woff2",
        _ => "application/octet-stream",
    }
}
pub(crate) fn asset(path: &str) -> Result<Response> {
    let file = Assets::get(path).ok_or_else(Error::missing)?;
    Ok(([(header::CONTENT_TYPE, mime(path))], file.data.into_owned()).into_response())
}
pub(crate) fn attachment(file: &str, filename: &str, data: Vec<u8>) -> Response {
    let disp = if file == "preview.png" {
        "inline"
    } else {
        "attachment"
    };
    (
        [
            (header::CONTENT_TYPE, mime(file).to_owned()),
            (
                header::CONTENT_DISPOSITION,
                format!("{disp}; filename=\"{filename}\""),
            ),
        ],
        data,
    )
        .into_response()
}
