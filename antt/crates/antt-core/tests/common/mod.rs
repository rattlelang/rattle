// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! What both test programs use.

use std::path::PathBuf;
use std::process::{Command, Output, Stdio};
use std::sync::mpsc;
use std::time::Duration;

/// An empty folder that goes when this is dropped.
pub struct Scratch(pub PathBuf);

impl Scratch {
    pub fn new(tag: &str) -> Scratch {
        let at = std::env::temp_dir().join(format!("antt-core-{tag}-{}", std::process::id()));
        _ = std::fs::remove_dir_all(&at);
        std::fs::create_dir_all(&at).expect("a folder");
        Scratch(at)
    }

    /// Writes `bytes` at `path` in the folder. The result is the whole path.
    pub fn put(&self, path: &str, bytes: impl AsRef<[u8]>) -> String {
        let at = self.0.join(path);
        std::fs::create_dir_all(at.parent().expect("a folder")).expect("a folder");
        std::fs::write(&at, bytes).expect("a file");
        self.at(path)
    }

    pub fn at(&self, path: &str) -> String {
        self.0.join(path).to_str().expect("text").into()
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Runs `antt-core`, and kills it if it isn't done in 300 seconds. Not GNU
/// `timeout`, which macOS doesn't have.
fn within_300_seconds(args: &[&str]) -> Output {
    let child = Command::new(env!("CARGO_BIN_EXE_antt-core"))
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("it runs");
    let id = child.id().to_string();
    let (done, wait) = mpsc::channel();
    std::thread::spawn(move || done.send(child.wait_with_output()));
    match wait.recv_timeout(Duration::from_secs(300)) {
        Ok(run) => run.expect("it runs"),
        Err(_) => {
            _ = Command::new("kill").args(["-KILL", &id]).status();
            panic!("{args:?}: not done in 300 seconds");
        }
    }
}

/// The exit status, and what was printed: standard output, then standard error.
pub fn core(args: &[&str]) -> (i32, String) {
    let run = within_300_seconds(args);
    let said = String::from_utf8([run.stdout, run.stderr].concat()).expect("text");
    (run.status.code().expect("an exit status"), said)
}

/// On one thread, and in the same words on several.
#[track_caller]
pub fn ends(args: &[&str], status: i32, words: &[&str]) {
    let (got, said) = core(args);
    assert_eq!(got, status, "{args:?}:\n{said}");
    if !args.contains(&"-j") {
        let (got, again) = core(&[&["-j", "4"], args].concat());
        assert!(
            got == status && (got == 3 || again == said),
            "{args:?}:\n{again}"
        );
    }
    for it in words {
        assert!(said.contains(it), "{args:?}: no `{it}` in\n{said}");
    }
}
