//! Canonical catalog, typed public API and validation, shared by all transports.
use crate::error::{Error, Result, ensure};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{collections::HashSet, sync::LazyLock};

const RAW: &str = include_str!("../../../src/geophysics_forward_plotting/studio/catalog.json");
pub const DIVERGING: &[&str] = &["RdBu_r", "seismic", "coolwarm", "PuOr_r", "BrBG", "gray"];
pub const SEQUENTIAL: &[&str] = &[
    "viridis", "cividis", "magma", "inferno", "plasma", "turbo", "Blues", "gray",
];
pub static SPECS: LazyLock<Vec<Spec>> =
    LazyLock::new(|| serde_json::from_str(RAW).expect("embedded catalog"));

#[derive(Debug, Clone, Deserialize, Serialize, JsonSchema, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Sampling {
    /// Horizontal spacing in kilometres.
    pub dx: f64,
    /// Positive vertical spacing in seconds (time) or kilometres (depth or north).
    pub dy: f64,
    /// First horizontal sample centre in kilometres.
    pub x0: f64,
    /// First vertical sample centre in seconds or kilometres.
    pub y0: f64,
    /// yx for vertical-by-horizontal arrays, xy for transposed inputs.
    pub order: String,
}

#[derive(Deserialize, Serialize, Debug)]
pub struct Spec {
    pub id: String,
    pub name: String,
    pub en: String,
    pub group: String,
    pub purpose: String,
    pub note: String,
    pub layout: String,
    pub columns: Vec<String>,
    pub quantity: String,
    pub palette: String,
    pub signed: bool,
    pub example: Option<Sampling>,
}

pub fn spec(id: &str) -> Result<&'static Spec> {
    SPECS
        .iter()
        .find(|s| s.id == id)
        .ok_or_else(|| Error::invalid("未知图型，请从图型库中选择"))
}

pub fn search(query: &str) -> Vec<&'static Spec> {
    let q = query.trim().to_lowercase();
    SPECS
        .iter()
        .filter(|s| {
            [&s.id, &s.name, &s.en, &s.group, &s.purpose, &s.note]
                .into_iter()
                .chain(s.columns.iter())
                .any(|x| x.to_lowercase().contains(&q))
        })
        .collect()
}

pub fn catalog() -> Value {
    let mut groups: Vec<(&str, usize)> = vec![];
    let items: Vec<_> = SPECS
        .iter()
        .map(|s| {
            if let Some(row) = groups.iter_mut().find(|g| g.0 == s.group) {
                row.1 += 1
            } else {
                groups.push((&s.group, 1))
            }
            let mut obj = json!(s);
            obj["demo"] = json!(Request::demo(&s.id).resolve().expect("demo request"));
            obj
        })
        .collect();
    json!({"figures":items, "groups":groups, "total":items.len(),
        "palettes":{"diverging":DIVERGING,"sequential":SEQUENTIAL},
        "version":crate::release_version()})
}

#[derive(Debug, Clone, Default, Deserialize, Serialize, JsonSchema)]
#[serde(deny_unknown_fields)]
pub struct Request {
    /// Exact figure id returned by list_figures.
    pub figure: String,
    /// demo uses synthetic data. data requires dataset IDs and, for grids, sampling.
    pub source: String,
    /// IDs returned by import_dataset or list_datasets. Error maps take prediction first, reference second.
    #[serde(default)]
    pub datasets: Vec<String>,
    /// Required for user grids. Omit for column tables, which supply their own coordinates.
    pub sampling: Option<Sampling>,
    /// Physical region [x_min, x_max, y_min, y_max] in km and km or s.
    /// Crops both plots and metrics to common sample centres. Comparisons and errors only.
    pub region: Option<[f64; 4]>,
    /// Export a profile across all methods at this depth (km) or time (s).
    /// The nearest sample inside the comparison region is used.
    pub profile_at: Option<f64>,
    /// Optional companion page comparing every other method to the first.
    /// signed, absolute or relative. Its global range is separate from the main page.
    pub residuals: Option<String>,
    /// Fixed main image color limits [min, max] instead of percentile clipping.
    /// Signed ranges must be symmetric about zero.
    pub clim: Option<[f64; 2]>,
    /// depth or time for method comparisons or error maps.
    pub vertical: Option<String>,
    /// amplitude, pressure (Pa) or velocity (m/s), depending on the template.
    pub field: Option<String>,
    /// Ordered names for comparison panels, convergence lines or runtime rows.
    #[serde(default)]
    pub methods: Vec<String>,
    /// Figure title, empty to omit.
    pub title: Option<String>,
    pub palette: Option<String>,
    /// Paper width in inches. Choose 3.5, 5.5 or 7. Method comparison, well logs,
    /// impedance and performance require 7.
    pub width: Option<f64>,
    /// 300, 450 or 600 (default).
    pub dpi: Option<u16>,
    /// Clip percentile 90..100, default 99 for signed sections, 100 otherwise.
    pub percentile: Option<f64>,
    /// signed, absolute or relative.
    pub error_mode: Option<String>,
    /// Trace stride for wiggles.
    pub skip: Option<u32>,
    pub gain: Option<f64>,
    /// Include SVG alongside PNG, PDF and reproducibility manifest.
    #[serde(default)]
    pub svg: bool,
}

fn valid_text(text: &str, limit: usize) -> bool {
    text.chars().count() <= limit && !text.chars().any(char::is_control)
}

impl Request {
    pub fn demo(id: &str) -> Self {
        Self {
            figure: id.to_owned(),
            source: "demo".to_owned(),
            ..Self::default()
        }
    }
    /// Resolves defaults only after the source and physical axis contracts have been checked.
    /// Persisting the resolved request prevents future default changes from altering a replay.
    pub fn resolve(mut self) -> Result<Self> {
        let s = spec(&self.figure)?;
        let key = s.id.as_str();
        let demo = self.source == "demo";
        let paired = matches!(key, "multi_method_comparison" | "error_map");
        ensure(
            matches!(self.source.as_str(), "demo" | "data"),
            "source 必须为 demo 或 data",
        )?;
        let n = self.datasets.len();
        ensure(
            if demo {
                n == 0
            } else {
                match key {
                    "multi_method_comparison" => (2..=4).contains(&n),
                    "error_map" => n == 2,
                    _ => n == 1,
                }
            },
            "请检查数据来源与文件数量，示例模式不接受数据文件",
        )?;
        for id in &self.datasets {
            check_id(id)?;
        }
        if let Some([left, right, top, bottom]) = self.region {
            ensure(
                paired && left < right && top < bottom,
                "对比区域要求最小坐标小于最大坐标",
            )?;
        }
        ensure(
            self.profile_at.is_none() || paired,
            "仅方法对比与误差图可导出剖面曲线",
        )?;
        if let Some(mode) = &self.residuals {
            ensure(
                key == "multi_method_comparison"
                    && matches!(mode.as_str(), "signed" | "absolute" | "relative"),
                "残差组图仅用于多方法对比，请指定 signed、absolute 或 relative",
            )?;
        }
        if !demo && paired {
            ensure(self.vertical.is_some(), "对比前请指定时间域或深度域")?;
        }
        let vertical = self.vertical.get_or_insert_with(|| s.layout.clone());
        if !demo && paired {
            ensure(
                matches!(vertical.as_str(), "time" | "depth"),
                "请明确对比图的时间域或深度域",
            )?;
        } else {
            ensure(*vertical == s.layout, "图型与物理纵轴不匹配")?;
        }
        if demo {
            ensure(
                self.sampling.is_none() || self.sampling == s.example,
                "示例的物理采样不能修改",
            )?;
            self.sampling = s.example.clone();
        } else if s.layout == "table" {
            ensure(self.sampling.is_none(), "表格通过数据列指定坐标")?;
        } else {
            let a = self
                .sampling
                .as_ref()
                .ok_or_else(|| Error::invalid("请明确网格间距、原点和数组顺序"))?;
            ensure(
                (1e-9..=1e6).contains(&a.dx)
                    && (1e-9..=1e6).contains(&a.dy)
                    && a.x0.abs() <= 1e8
                    && a.y0.abs() <= 1e8,
                "采样间距需在 1e-9 至 1e6 之间，原点绝对值不超过 1e8",
            )?;
            ensure(
                a.dx > 8. * f64::EPSILON * a.x0.abs() && a.dy > 8. * f64::EPSILON * a.y0.abs(),
                "原点相对采样间距过大，无法精确区分采样点，请转换为局部坐标",
            )?;
            ensure(
                matches!(a.order.as_str(), "xy" | "yx"),
                "order 需要指定为 yx 或 xy",
            )?;
        }
        let field = match key {
            "shot_record"
            | "seismic_section"
            | "wavefield_snapshot"
            | "multi_method_comparison"
            | "error_map" => {
                let field = self
                    .field
                    .get_or_insert_with(|| "amplitude".into())
                    .as_str();
                ensure(
                    field == "amplitude"
                        || !demo && (field == "pressure" || paired && field == "velocity"),
                    "当前图型或数据源不支持该物理量",
                )?;
                field
            }
            "velocity_model" => {
                ensure(
                    self.field.as_deref().is_none_or(|f| f == "velocity"),
                    "速度模型单位为 m/s",
                )?;
                self.field = Some("velocity".into());
                "velocity"
            }
            _ => {
                ensure(
                    self.field.is_none(),
                    "当前图型的物理量由输入契约固定，无需指定 field",
                )?;
                ""
            }
        };
        let mode = self
            .error_mode
            .get_or_insert_with(|| "signed".into())
            .as_str();
        ensure(
            mode == "signed" || (key == "error_map" && matches!(mode, "absolute" | "relative")),
            "未知误差定义",
        )?;
        let signed = if key == "error_map" {
            mode != "absolute"
        } else {
            s.signed && field != "velocity"
        };
        if let Some([lo, hi]) = self.clim {
            ensure(
                !s.palette.is_empty()
                    && s.layout != "table"
                    && lo < hi
                    && lo.abs().max(hi.abs()) <= 1e80,
                "网格的固定色限必须为递增的两个有限值",
            )?;
            ensure(!signed || lo == -hi, "有符号数据必须设置关于零对称的色限")?;
            ensure(
                key != "resistivity_section" || lo > 0.,
                "对数电阻率色限必须为正",
            )?;
        }
        let palette = self.palette.get_or_insert_with(|| {
            if signed == s.signed {
                s.palette.clone()
            } else {
                "viridis".into()
            }
        });
        let base = palette.strip_suffix("_r").unwrap_or(palette);
        let choices = if signed { DIVERGING } else { SEQUENTIAL };
        ensure(
            if s.palette.is_empty() {
                palette.is_empty()
            } else {
                choices
                    .iter()
                    .any(|p| p.strip_suffix("_r").unwrap_or(p) == base)
            },
            "色图与物理量不匹配，请使用相应的发散或顺序色图",
        )?;
        let default_methods = match key {
            "multi_method_comparison" if demo => {
                vec!["Reference", "Method A", "Method B", "Method C"]
            }
            "performance" if demo => vec!["Baseline", "A", "B", "C"],
            "convergence" => vec!["Method A", "Method B"],
            _ => vec![],
        };
        if self.methods.is_empty() {
            self.methods = default_methods.into_iter().map(String::from).collect();
        }
        let m = self.methods.len();
        ensure(
            match key {
                "multi_method_comparison" => {
                    if demo {
                        (2..=4).contains(&m)
                    } else {
                        m == n
                    }
                }
                "performance" => {
                    if demo {
                        m == 4
                    } else {
                        (2..=8).contains(&m)
                    }
                }
                "convergence" => m == 2,
                _ => m == 0,
            },
            "请逐一指定方法名并检查数量",
        )?;
        let mut names = HashSet::new();
        for name in &mut self.methods {
            *name = name.trim().to_owned();
            ensure(
                !name.is_empty()
                    && valid_text(name, 20)
                    && names.insert(name.to_lowercase())
                    && !name.starts_with(['=', '+', '-', '@']),
                "方法名需唯一且不超过 20 字，首字符不能是 = + - @",
            )?;
        }
        let title = self.title.get_or_insert_with(|| s.en.clone());
        ensure(
            valid_text(title, 80),
            "图题最多 80 字，不允许换行或控制字符",
        )?;
        let width = *self.width.get_or_insert(7.);
        ensure(
            [3.5, 5.5, 7.].contains(&width),
            "请选择 3.5、5.5 或 7 英寸版面",
        )?;
        if matches!(
            key,
            "multi_method_comparison" | "well_logs" | "impedance" | "performance"
        ) {
            ensure(width == 7., "并排图请使用 7 英寸双栏版面")?;
        }
        ensure(
            [300, 450, 600].contains(self.dpi.get_or_insert(600)),
            "出版分辨率支持 300、450 或 600 dpi",
        )?;
        ensure(
            (90.0..=100.0).contains(
                self.percentile
                    .get_or_insert(if signed { 99. } else { 100. }),
            ),
            "百分位需在 90 至 100 之间",
        )?;
        ensure(
            (1..=10000).contains(self.skip.get_or_insert(10))
                && (0.05..=8.).contains(self.gain.get_or_insert(1.)),
            "抽道间隔或增益不在允许范围内",
        )?;
        Ok(self)
    }
}

pub fn check_id(id: &str) -> Result<()> {
    ensure(
        id.len() == 32 && id.bytes().all(|b| b.is_ascii_hexdigit()),
        "无效的记录编号",
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn unique_and_runnable() {
        let mut ids = HashSet::new();
        for s in SPECS.iter() {
            assert!(ids.insert(&s.id));
            assert!(s.id.bytes().all(|b| b.is_ascii_lowercase() || b == b'_'));
            let r = Request::demo(&s.id).resolve().unwrap();
            assert_eq!(json!(r), json!(r.clone().resolve().unwrap()));
        }
        assert_eq!(catalog()["total"], ids.len());
    }
    #[test]
    fn bad_requests() {
        let mut r = Request::demo("shot_record");
        r.palette = Some("magma".into());
        assert!(r.resolve().is_err());
        let mut r = Request::demo("velocity_model");
        r.source = "data".into();
        r.datasets = vec!["a".repeat(32)];
        assert!(r.resolve().is_err());
        let mut table = Request::demo("convergence");
        table.source = "data".into();
        table.datasets = vec!["a".repeat(32)];
        assert!(table.clone().resolve().is_ok());
        table.sampling = spec("shot_record").unwrap().example.clone();
        assert!(table.resolve().is_err());
        for key in [
            "multi_method_comparison",
            "well_logs",
            "impedance",
            "performance",
        ] {
            let mut r = Request::demo(key);
            r.width = Some(3.5);
            assert!(r.resolve().is_err(), "{key}");
        }
        assert!(check_id("../credentials").is_err());
        assert!(
            serde_json::from_str::<Request>(r#"{"figure":"x","source":"demo","output_dir":"C:/"}"#)
                .is_err()
        );
    }
}
