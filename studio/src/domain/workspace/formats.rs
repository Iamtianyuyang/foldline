//! Import options, slice selection and name validation shared by local and HTTP callers.
use super::{KEY_FORMATS, MAX_VALUES, SEISMIC_FORMATS};
use crate::error::{Error, Result, ensure};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::path::Path;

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

pub(crate) fn reserved_name(name: &str) -> bool {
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

pub(crate) fn local_name(path: &Path) -> Result<&str> {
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
