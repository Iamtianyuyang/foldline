use super::*;

#[test]
fn comparison_requires_explicit_semantics() {
    let valid = json!({
        "figure":"multi_method_comparison","source":"data","vertical":"time","field":"pressure",
        "datasets":["a".repeat(32),"b".repeat(32)],"methods":["Observed","Computed"],
        "sampling":{"x0":-5,"y0":0,"dx":0.01,"dy":0.002,"order":"yx"},
        "clim":[-20,20],"profile_at":0,"region":[-2,3,0,0.5],"residuals":"signed"
    });
    let resolve = |v| {
        serde_json::from_value::<catalog::Request>(v)
            .unwrap()
            .resolve()
    };
    assert!(resolve(valid.clone()).is_ok());
    for (k, v) in [
        ("methods", json!(["x", "X"])),
        ("methods", json!(["x", "=1"])),
        ("vertical", json!("map")),
        ("vertical", json!(null)),
        ("clim", json!([-2, 5])),
        ("clim", json!([0, 0])),
        ("region", json!([1, 1, 0, 1])),
        ("residuals", json!("bad")),
        ("width", json!(3.5)),
        ("dpi", json!(96)),
        ("palette", json!("magma")),
    ] {
        let mut candidate = valid.clone();
        candidate[k] = v;
        assert!(resolve(candidate).is_err(), "invalid field {k}");
    }
}
