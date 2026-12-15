use axum::{
    Json,
    http::StatusCode,
    response::{IntoResponse, Response},
};
use serde_json::json;
use std::fmt;

#[derive(Debug)]
pub struct Error(pub StatusCode, pub String);
pub type Result<T> = std::result::Result<T, Error>;

impl Error {
    pub fn invalid(msg: impl Into<String>) -> Self {
        Self(StatusCode::UNPROCESSABLE_ENTITY, msg.into())
    }
    pub fn missing() -> Self {
        Self(StatusCode::NOT_FOUND, "未找到记录或文件".into())
    }
    pub fn engine(msg: impl Into<String>) -> Self {
        Self(StatusCode::BAD_GATEWAY, msg.into())
    }
}
impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.1)
    }
}
impl std::error::Error for Error {}
impl From<std::io::Error> for Error {
    fn from(err: std::io::Error) -> Self {
        if err.kind() == std::io::ErrorKind::NotFound {
            return Self::missing();
        }
        eprintln!("storage error: {err}");
        Self(
            StatusCode::INTERNAL_SERVER_ERROR,
            "工作目录读写失败，请检查权限和磁盘空间".into(),
        )
    }
}
impl From<serde_json::Error> for Error {
    fn from(err: serde_json::Error) -> Self {
        Self::invalid(format!("JSON 格式有误 · {err}"))
    }
}
impl IntoResponse for Error {
    fn into_response(self) -> Response {
        (
            self.0,
            Json(json!({"error": self.1, "status":self.0.as_u16()})),
        )
            .into_response()
    }
}
pub fn ensure(ok: bool, msg: &str) -> Result<()> {
    if ok { Ok(()) } else { Err(Error::invalid(msg)) }
}
