// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Qualified operators written behind the keyword `package.` vs behind a named block `«package»` (E302).

use antt_elab::session::{CheckOptions, Checked, MemoryModules, NoModules, Status, check_with};

const X: &str = "\
pub data ℕ : Type 0 where
  zero : ℕ
  suc : ℕ → ℕ

infixl 6 ◌+◌
abbrev pub ◌+◌ : ℕ → ℕ → ℕ
zero + m = m
suc n + m = suc (n + m)
";

const FILES: [(&str, &str); 2] = [("lib", "pub mod X\npub mod Use\n"), ("lib.X", X)];

const HEADER: &str = "use lib.X\nfrom lib.X use ℕ, zero, suc\n\n";

fn run_as(files: &[(&str, &str)], module: &str, text: &str) -> Checked {
    let map = files
        .iter()
        .map(|(k, v)| ((*k).to_string(), (*v).to_string()))
        .collect();
    let mut modules = MemoryModules(map);
    let (module, text) = (module.to_string(), text.to_string());
    antt_terms::with_large_stack(move |stack| {
        check_with(&text, &module, &mut modules, CheckOptions::on(stack))
    })
}

/// The `package.` keyword and a named block `«package»` do not name the same operators.
#[test]
fn package_keyword_and_escaped_package_block_do_not_collide() {
    let block = "\
mod «package» where
  pub mod lib where
    pub mod X where
      infixl 6 ◌+◌
      abbrev pub ◌+◌ : ℕ → ℕ → ℕ
      a + b = zero
";
    let text = format!(
        "{HEADER}{block}
first : Path ℕ ((suc zero «package».lib.X.+ suc zero) package.lib.X.+ (suc zero package.lib.X.+ suc zero)) (suc (suc zero))
first = λ i. suc (suc zero)

second : Path ℕ ((suc zero package.lib.X.+ suc zero) package.lib.X.+ (suc zero «package».lib.X.+ suc zero)) (suc (suc zero))
second = λ i. suc (suc zero)

bad : Path ℕ (suc zero «package».lib.X.+ suc zero) (suc zero package.lib.X.+ suc zero)
bad = λ i. zero
"
    );
    let c = run_as(&FILES, "lib.Use", &text);
    assert!(c.stopped.is_none(), "{:?}", c.stopped);
    for name in ["first", "second"] {
        let d = c.decls.iter().find(|d| d.name == name).expect(name);
        assert_eq!(d.status, Status::Admitted, "{name}: {:?}", d.errors);
    }
    let bad = c.decls.iter().find(|d| d.name == "bad").expect("bad");
    assert_ne!(bad.status, Status::Admitted);
}

#[test]
fn escaped_package_operator_error_does_not_double_escape() {
    let text = format!(
        "{HEADER}mod «package» where
  infixl 6 ◌+◌
  abbrev pub ◌+◌ : ℕ → ℕ → ℕ
  a + b = zero

f : ℕ
f = «package».+ zero
"
    );
    let c = run_as(&FILES, "lib.Use", &text);
    let said = c
        .stopped
        .as_ref()
        .map(|e| e.words().into_owned())
        .or_else(|| {
            c.decls
                .iter()
                .find_map(|d| d.errors.first().map(|e| e.message.to_string()))
        })
        .unwrap_or_default();
    assert!(said.contains("«package».+"), "{said}");
    assert!(!said.contains("««package»»"), "{said}");
}

#[test]
fn session_operators_distinguishes_escaped_package_from_keyword() {
    let text = "x = a «package».+ b package.lib.X.+ c\n";
    let found = antt_elab::session::operators::brought(
        "U",
        text,
        &mut NoModules,
        Default::default(),
        antt_terms::StackBudget::UNLIMITED,
    );
    let found = found.expect("it spells no operator");
    let names: Vec<&str> = found.iter().map(|(name, _)| name.as_str()).collect();
    assert!(names.contains(&"«package».+"), "{found:?}");
    assert!(names.contains(&"package.lib.X.+"), "{found:?}");
    assert!(!names.contains(&"package.+"), "{found:?}");
}

/// The formatter takes parentheses away around a name, but not behind an operator of which the name could be a part. It writes `x ∷ []` as a
/// list, but not where an operator could stand in `x`. Of an operator behind a module `«package»` it knew neither, and
/// `pick also also c` lacks an operand.
#[test]
fn the_formatter_knows_an_operator_behind_escaped_package() {
    let part = "from lib.X use ℕ\n\ninfix 5 pick◌also◌\nabbrev pub pick◌also◌ : ℕ → ℕ → ℕ\npick a also b = a\n\ninfixl 4 ◌⊕◌\nabbrev pub ◌⊕◌ : ℕ → ℕ → ℕ\na ⊕ b = a\n";
    let files = [
        ("lib", "pub mod X\npub mod D\npub mod Use\n"),
        ("lib.X", X),
        ("lib.D", "pub mod «package»\npub mod plain\n"),
        ("lib.D.package", part),
        ("lib.D.plain", part),
    ];
    let laid_out = |text: &str| {
        let map = files.iter().map(|(k, v)| (k.to_string(), v.to_string()));
        let (text, mut modules) = (text.to_string(), MemoryModules(map.collect()));
        antt_terms::with_large_stack(move |stack| {
            let (natives, plugins) = Default::default();
            let brought = antt_elab::session::operators::brought(
                "lib.Use",
                &text,
                &mut modules,
                natives,
                stack,
            );
            let brought = brought.expect("each module can be read");
            antt_elab::fmt::format_among(&text, stack, &plugins, &brought, 100)
        })
    };
    let mut wrong = Vec::new();
    for path in ["plain", "«package»"] {
        for behind in ["", "package.lib.D."] {
            let written = format!("{behind}{path}");
            let header = format!("use lib.D.{path}\nfrom lib.X use ℕ\n\n");
            let part = format!("{header}f : ℕ → ℕ → ℕ\nf also c = {written}.pick (also) also c\n");
            let c = run_as(&files, "lib.Use", &part);
            assert!(c.stopped.is_none(), "{written}: {:?}", c.stopped);
            assert_eq!(c.decls[0].status, Status::Admitted, "{written}");
            let list = format!(
                "{header}data L : Type 0 where\n  infixr 5 ◌∷◌\n  [] : L\n  ◌∷◌ : ℕ → L → L\n\nx = a {written}.⊕ b ∷ []\n"
            );
            let changed = |text: &String| laid_out(text).as_ref() != Ok(text);
            wrong.extend([part, list].into_iter().filter(changed));
        }
    }
    assert!(wrong.is_empty(), "laid out otherwise: {wrong:#?}");
}
