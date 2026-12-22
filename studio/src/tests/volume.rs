use super::*;

#[test]
fn volume_slices_bound_the_plane_not_the_entire_input() {
    let mut raw = json!({
        "dtype":"float32", "order":"C","endianness":"little",
        "shape":[40_000,8000,8000],"slice":{"axis":0,"index":39_999,"transpose":true}
    });
    let valid = |ext, value| {
        serde_json::from_value::<Options>(value)
            .unwrap()
            .validate(ext)
            .is_ok()
    };
    assert!(valid("dat", raw.clone()));
    assert!(valid("bin", raw.clone()));
    raw["slice"]["index"] = json!(40_000);
    assert!(!valid("bin", raw.clone()));
    raw["slice"] = json!({"axis":1,"index":0});
    assert!(!valid("bin", raw.clone()));
    raw["slice"] = json!({"axis":3,"index":0});
    assert!(!valid("bin", raw.clone()));
    raw["slice"] = json!(null);
    assert!(!valid("bin", raw));
    let slice = json!({"axis":2,"index":10});
    for ext in ["npy", "mat", "h5", "hdf5", "nc", "nc4"] {
        assert!(valid(ext, json!({"slice":slice})));
    }
    for ext in ["npz", "dat", "xlsx", "csv", "segy", "sgy", "su"] {
        assert!(!valid(ext, json!({"slice":slice})));
    }
    for ext in ["segy", "sgy", "su"] {
        let mut options = json!({"shape":[2,3,20], "slice":slice, "endian":"little"});
        assert!(valid(ext, options.clone()));
        options["slice"]["transpose"] = json!(true);
        assert!(!valid(ext, options));
    }
    assert!(serde_json::from_value::<Options>(json!({"slice":{"axis":0,"index":-1}})).is_err());
}
