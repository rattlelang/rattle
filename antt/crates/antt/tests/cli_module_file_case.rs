// Copyright 2026 Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! A declared module is read only from a file that bears its very name (docs/packaging.md §2.2). Where the file
//! system ignores case, as macOS's does by default, a file of another spelling is found under the module's name, and
//! the walk of the source root may not list it: without a refusal it would be declared, never read, and accepted.
//!
//! Where the file system tells the spellings apart these cases hold anyway. Elsewhere than on macOS, run them with
//! `TMPDIR` in a folder that ignores case to try the refusal itself.

mod common;

use std::path::PathBuf;
use std::process::Command;

/// Not well typed: a check that read it would refuse it, and one that says yes did not.
const BAD: &str = "bad : Type 0\nbad = tt\n";

/// A fresh project, removed on drop.
struct Room(PathBuf);

impl Room {
    fn new(tag: &str, files: &[(&str, &str)]) -> Room {
        let root =
            std::env::temp_dir().join(format!("antt-file-case-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let project = ("antt-project.json", r#"{"name": "lib"}"#);
        for &(file, text) in [project].iter().chain(files) {
            let at = root.join(file);
            std::fs::create_dir_all(at.parent().expect("a folder")).expect("made");
            std::fs::write(at, text).expect("written");
        }
        Room(root)
    }

    /// The exit status of `antt <args>` in the project, and all that it printed and said.
    fn antt(&self, args: &[&str]) -> (Option<i32>, String) {
        let out = Command::new(common::antt_program())
            .args(args)
            .current_dir(&self.0)
            .env("ANTT_CACHE_DIR", self.0.join("cache"))
            .output()
            .expect("antt runs");
        let said = [out.stdout, out.stderr].concat();
        (out.status.code(), String::from_utf8_lossy(&said).into())
    }

    /// `check` and `report` of `at` refuse, for want of `module`'s file, and of a folder `interface` writes nothing.
    #[track_caller]
    fn refuses(&self, at: &str, module: &str) {
        let why = [
            format!("module `{module}`: it has no file"),
            // (a folder of another spelling: the module is looked for beside it)
            format!("module `{module}`: not found"),
        ];
        for command in ["check", "report"] {
            let (code, said) = self.antt(&[command, at]);
            assert!(
                code == Some(1) && why.iter().any(|why| said.contains(why)),
                "{command} {at}: {said}"
            );
        }
        // (`interface` takes a folder)
        if !at.ends_with(".antt") {
            let (code, said) = self.antt(&["interface", at, "out.iantt"]);
            assert!(
                code == Some(1) && said.contains("no interface was written"),
                "interface {at}: {said}"
            );
            assert!(!self.0.join("out.iantt").exists());
        }
    }
}

impl Drop for Room {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Nothing imports the child: only its `mod` line asks for it.
#[test]
fn a_declared_module_whose_file_is_spelled_otherwise_is_not_passed_over() {
    for (i, file) in [
        "src/m.Antt",
        "src/m.ANTT",
        "src/M.Antt",
        "src/m/Lib.Antt",
        "src/M/Lib.ANTT",
        "src/m/lib.ANTT",
    ]
    .into_iter()
    .enumerate()
    {
        let room = Room::new(
            &format!("unread-{i}"),
            &[("src/Lib.antt", "mod m\n"), (file, BAD)],
        );
        room.refuses("src", "lib.m");
        room.refuses(".", "lib.m");
    }
}

/// An import of a declared module reads no file of another spelling.
#[test]
fn an_import_of_a_declared_module_takes_no_file_of_another_spelling() {
    let lib = ("src/Lib.antt", "mod m\nmod u\n");
    let user = ("src/u.antt", "from lib.m use T\n\ny : Type 0\ny = T\n");
    let text = "pub T : Type 0\nT = Unit {0}\n";
    for (i, file) in ["src/M.antt", "src/m.Antt", "src/M/Lib.antt"]
        .into_iter()
        .enumerate()
    {
        let room = Room::new(&format!("import-{i}"), &[lib, user, (file, text)]);
        room.refuses("src/u.antt", "lib.m");
    }
    let room = Room::new("import-control", &[lib, user, ("src/m.antt", text)]);
    for args in [
        &["check", "src/u.antt"][..],
        &["report", "src/u.antt"],
        &["check", "src"],
        &["interface", "src", "out.iantt"],
    ] {
        let (code, said) = room.antt(args);
        assert_eq!(code, Some(0), "{args:?}: {said}");
    }
}

/// A folder of modules bears the module's very name too, and so does a file in a mounted library.
#[test]
fn a_folder_and_a_mounted_librarys_file_are_spelled_as_the_module() {
    let room = Room::new(
        "folder",
        &[
            ("src/Lib.antt", "mod s\n"),
            ("src/s.antt", "mod m\n"),
            ("src/S/m.antt", BAD),
        ],
    );
    room.refuses("src", "lib.s.m");

    let room = Room::new(
        "mounted",
        &[
            (
                "antt-project.json",
                r#"{"name": "lib", "mounts": {"dep": "dep"}}"#,
            ),
            ("src/Lib.antt", ""),
            ("dep/antt-project.json", r#"{"name": "dep"}"#),
            ("dep/src/Lib.antt", "mod m\n"),
            ("dep/src/m.Antt", BAD),
        ],
    );
    for command in ["check", "report"] {
        let (code, said) = room.antt(&[command, "."]);
        assert!(
            code == Some(1) && said.contains("module `dep.m`: it has no file"),
            "{command}: {said}"
        );
    }
}

/// A file that was checked, and then renamed to another spelling, is not taken from the cache.
#[test]
fn a_checked_file_that_is_renamed_to_another_spelling_is_missed() {
    let room = Room::new(
        "renamed",
        &[("src/Lib.antt", "mod m\n"), ("src/m.antt", "")],
    );
    let (code, said) = room.antt(&["check", "src"]);
    assert_eq!(code, Some(0), "{said}");
    // (by way of a third name: where case is ignored a change of case alone may not be one)
    let src = room.0.join("src");
    std::fs::rename(src.join("m.antt"), src.join("t")).expect("renamed");
    std::fs::rename(src.join("t"), src.join("m.Antt")).expect("renamed");
    room.refuses("src", "lib.m");
}

/// A declared module with no file at all, at any depth.
#[test]
fn a_declared_module_with_no_file_is_refused() {
    let room = Room::new("missing", &[("src/Lib.antt", "mod m\n")]);
    room.refuses("src", "lib.m");
    let room = Room::new(
        "missing-below",
        &[("src/Lib.antt", "mod s\n"), ("src/s.antt", "mod m\n")],
    );
    room.refuses("src", "lib.s.m");
}
