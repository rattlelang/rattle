// Copyright 2026 Open Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! Refuses a pattern that seems to compare with a value, but binds a variable.
//!
//! Whoever writes a variable goes on to use it, or writes `_`. So a variable that nothing uses was most likely meant as
//! a value, however it is spelled, and antt's parser knows which those are. A used one is refused only if its name looks
//! like a value. It may be a parameter's, since a variant's field has to be bound under its own name.

use antt_elab::plugin::Plugins;
use antt_elab::plugin::Refusal;
use antt_elab::plugin::TermNames;
use antt_elab::plugin::names_in_term;
use antt_elab::session::entry::BoundBy;
use antt_elab::session::entry::Built;
use antt_elab::session::entry::PatternVariable;
use antt_elab::span::Span;
use antt_elab::token::Guests;
use antt_terms::StackBudget;

use super::PROVERS;
use super::Replay;
use crate::import_line::placed;
use crate::term::Snippet;

const SUFFIXES: [&str; 14] = [
    "u8", "u16", "u32", "u64", "u128", "usize", "i8", "i16", "i32", "i64", "i128", "isize", "f32",
    "f64",
];

/// An author's text that may have a pattern.
pub(super) struct Written {
    pub(super) snippet: Snippet,
    /// Where it lies.
    pub(super) text: Span,
}

impl<'t> Replay<'_, '_, '_, 't> {
    /// The compiler's own patterns lie in none of `texts`. antt gives no warning, since it doesn't know the code's
    /// constants and literals.
    pub(super) fn check_matches(&self, built: &Built<'t>, texts: &[Written]) -> Result<(), Refusal> {
        if texts.is_empty() {
            return Ok(());
        }

        let mut variables = built.pattern_variables(&self.names);
        variables.retain(|it| may_seem_a_value(it.by));
        for Written { snippet, text } in texts {
            let mut own = variables.iter().filter(|it| text.covers(it.at)).peekable();
            if own.peek().is_none() {
                continue;
            }

            let names = names_of(snippet, self.filling.stack());
            for PatternVariable { at, name, .. } in own {
                let place = at.start - text.start + snippet.column;
                let advice = if reads_as_a_value(name) {
                    "compare with it by `≡`, write a variant's path, put spaces around an operator, or rename a variable"
                } else if !name.starts_with('_') && !is_used(&names, place) {
                    "it binds a variable that nothing uses, so write `_`, compare with a value by `≡`, or write a variant's path"
                } else {
                    continue;
                };
                let message = format!("`{name}` would match anything in a pattern; {advice}");
                return Err(Refusal::new(*at, message));
            }
        }
        Ok(())
    }
}

/// If the text can't be read, it uses none of its variables.
fn names_of(snippet: &Snippet, stack: StackBudget) -> TermNames {
    let (text, plugins) = (placed(snippet), Plugins::default());
    let whole = Span::new(0, text.len());
    names_in_term(&text, whole, &[], Guests::new(&plugins, stack)).unwrap_or_default()
}

/// Whether the text goes on to name the variable that is bound at `place`. A tactic may use one without naming it, so
/// then it counts as used if it is in scope there.
fn is_used(names: &TermNames, place: u32) -> bool {
    let bound = names.bound.iter().find(|it| it.at.start == place);
    names.mentioned.iter().any(|it| match it.binder {
        Some(binder) => binder.start == place,
        None => PROVERS.contains(&it.head()) && bound.is_some_and(|bound| bound.scope.covers(it.at)),
    })
}

/// An induction hypothesis, or a `{x}` that names an implicit argument, only looks like a name.
fn may_seem_a_value(by: BoundBy) -> bool {
    !matches!(by, BoundBy::Pun | BoundBy::Hypothesis)
}

/// Like `LIMIT`, `window-LIMIT`, `-1`, `&1`, `1u8`, `'a'`, `u8::MAX`, `x∷[]`, `n+1` and a macro's `$name`. antt takes
/// each for one name.
fn reads_as_a_value(name: &str) -> bool {
    let operand = name.trim_start_matches(['-', '&', '!']);
    let is_quoted = operand.len() > 2 && operand.starts_with('\'') && operand.ends_with('\'');
    is_in_capitals(operand)
        || is_an_inner_constant(operand)
        || is_a_number(operand)
        || operand.len() < name.len() && begins_a_literal(operand)
        || is_quoted
        || name.contains("::")
        || joins_two(name)
        || name.len() > 1 && name.starts_with('$')
}

/// `-0x80`, `-b'a'`, `&0xFF` and `!0b101` are literals with an operator, which antt takes for one name. So is every
/// name that starts with such an operator and then a digit or `b'`.
fn begins_a_literal(operand: &str) -> bool {
    operand.starts_with(|it: char| it.is_ascii_digit()) || operand.starts_with("b'")
}

/// A clause writes the constant `LIMIT` of a module `window` as `types.window-LIMIT`.
fn is_an_inner_constant(name: &str) -> bool {
    matches!(name.rsplit_once('-'), Some((outer, own)) if !outer.is_empty() && is_in_capitals(own))
}

/// A single capital is as likely a variable, also with a prime or an index. `MAX-1` is one name.
fn is_in_capitals(name: &str) -> bool {
    let is_index = |it: char| matches!(it, '\'' | '′' | '₀'..='₉');
    let name = name.trim_end_matches(is_index);
    let is_in_one = |it: char| it.is_uppercase() || it.is_ascii_digit() || it == '_' || it == '-';
    let begins_one = name.starts_with(char::is_uppercase);
    name.chars().nth(1).is_some() && begins_one && name.chars().all(is_in_one)
}

/// An operator without spaces around it is a part of the name. A `-` joins words too, unless a number follows.
fn joins_two(name: &str) -> bool {
    let subtracts = matches!(name.rsplit_once('-'), Some((first, last)) if !first.is_empty() && is_a_number(last));
    subtracts || name.contains(['∷', '+', '*']) && name.chars().count() > 1
}

/// `0<n` and `2n` are good names for variables.
fn is_a_number(name: &str) -> bool {
    let digits = SUFFIXES.iter().find_map(|it| name.strip_suffix(it)).unwrap_or(name);
    let begins_one = digits.starts_with(|it: char| it.is_ascii_digit());
    begins_one && digits.replace('_', "").parse::<f64>().is_ok()
}
