// SPDX-License-Identifier: EUPL-1.2
fn main() {
    println!("cargo:rerun-if-env-changed=STRATO_LIB_DIR");
    let path=std::env::var("STRATO_LIB_DIR").expect("Set STRATO_LIB_DIR to the CMake static library directory");
    println!("cargo:rustc-link-search=native={path}");
    println!("cargo:rustc-link-lib=static=strato_abi");
    match std::env::var("CARGO_CFG_TARGET_OS").as_deref() {
        Ok("linux") => println!("cargo:rustc-link-lib=dylib=stdc++"),
        Ok("macos") | Ok("ios") => println!("cargo:rustc-link-lib=dylib=c++"),
        Ok("windows") => {},
        _ => panic!("Unqualified target: configure native C++ runtime linkage"),
    }
}
