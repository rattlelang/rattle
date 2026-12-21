// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! What a term has at each position of a λ or an application, from antt's parser alone.

use std::collections::BTreeSet;
use std::ops::RangeInclusive;

use antt_elab::cst::Cst;
use antt_elab::cst::Decl;
use antt_elab::cst::Expr;
use antt_elab::cst::Item;
use antt_elab::cst::LamBinder;
use antt_elab::cst::LetLhs;
use antt_elab::cst::Stmt;
use antt_elab::layout::layout;
use antt_elab::parse::parse;
use antt_elab::token::TokIx;
use antt_elab::token::TokKind;
use antt_elab::token::lex;
use antt_terms::StackBudget;

use crate::outline::Names;
use crate::product::as_file;
use crate::product::may_spell;
use crate::stacks::on_large_stack;
use crate::term::Snippet;

/// The binders of a term that is one λ. A pattern or an implicit binder has the empty name, and any
/// other term has no binders.
pub fn binders(text: &str) -> Names {
    let file = as_file(text);
    on_large_stack(move |stack| {
        Names(read_binders(&file, stack).unwrap_or_default())
    })
}

/// For each use of the name `head`, the text of its argument at `index`, which is empty if it has none.
/// `a.m.f` counts as a use of `m.f`, but not of `f`. A term that doesn't parse has no uses.
/// The head `.f` stands for each name whose last part is `f`, wherever it is, and a term that doesn't
/// parse has one. A use then gives that name first, then `↦` if it ends a case's pattern or an item of
/// a tuple there. The head `f.` likewise stands for `f` and each name like `f.a` or `f-a`.
pub fn arguments(text: &str, head: &str, index: usize) -> Names {
    // This only saves parsing.
    if outer_part(head).is_none() && !may_spell(text, head) {
        return Names(Vec::new());
    }

    let (file, head) = (as_file(text), head.to_string());
    on_large_stack(move |stack| {
        let unread = || match outer_part(&head) {
            Some(part) => vec![part.to_string(), String::new(), String::new()],
            None => Vec::new(),
        };
        Names(read_arguments(&file, &head, index, stack).unwrap_or_else(unread))
    })
}

/// The `f` of `.f` or `f.`.
fn outer_part(head: &str) -> Option<&str> {
    head.strip_prefix('.').or(head.strip_suffix('.'))
}

/// Whether one of the term's patterns has a `$name`, which it would then bind afresh: a case's left side,
/// or what takes a tuple or a record apart in a `let`, a λ or a `do`. A term that doesn't parse may have
/// one.
pub(crate) fn has_dollar_pattern(snippet: &Snippet, stack: StackBudget) -> bool {
    // This only saves parsing.
    let may_have = snippet.text.contains('$');
    may_have && read_dollar_pattern(snippet, stack).unwrap_or(true)
}

fn read_dollar_pattern(snippet: &Snippet, stack: StackBudget) -> Option<bool> {
    let file = as_file(&(" ".repeat(snippet.column as usize) + &snippet.text));
    let tokens = layout(&file, lex(&file).ok()?).ok()?;
    let tree = parse(&file, &tokens, stack).ok()?;

    let patterns = patterns_in(&tree).into_iter().chain(parts_in(&tree));
    let in_patterns = patterns.flatten();
    let mut words = in_patterns.map(|it| tokens.text(&file, TokIx(it)));
    Some(words.any(|word| word.len() > 1 && word.starts_with('$')))
}

/// The names with no path on the left side of the term's cases that read as a constant, like `LIMIT`, or as a
/// literal, like `1u8`, `-1` or `'a'`. antt takes those literals for names, but not a plain numeral. A term that
/// doesn't parse has none.
pub(crate) fn values_in_patterns(snippet: &Snippet, stack: StackBudget) -> Vec<String> {
    // This only saves parsing.
    if !snippet.text.contains('↦') {
        return Vec::new();
    }

    let words = words_in_cases(snippet, stack).unwrap_or_default().into_iter();
    let names = words.filter(|(kind, _)| *kind == TokKind::Name).map(|(_, name)| name);
    names.filter(|it| is_like_a_constant(it) || is_like_a_literal(it)).collect()
}

/// A single capital is as likely a variable.
fn is_like_a_constant(name: &str) -> bool {
    let is_in_one = |it: char| it.is_ascii_uppercase() || it.is_ascii_digit() || it == '_';
    let begins_one = name.starts_with(|it: char| it.is_ascii_uppercase());
    name.len() > 1 && begins_one && name.chars().all(is_in_one)
}

fn is_like_a_literal(name: &str) -> bool {
    let number = name.strip_prefix('-').unwrap_or(name);
    number.starts_with(|it: char| it.is_ascii_digit()) || name.starts_with('\'')
}

/// All that is on the left side of the term's cases.
fn words_in_cases(snippet: &Snippet, stack: StackBudget) -> Option<Vec<(TokKind, String)>> {
    let file = as_file(&(" ".repeat(snippet.column as usize) + &snippet.text));
    let tokens = layout(&file, lex(&file).ok()?).ok()?;
    let tree = parse(&file, &tokens, stack).ok()?;

    let in_patterns = patterns_in(&tree).into_iter().flatten().map(TokIx);
    let words = in_patterns.map(|it| (tokens.kind(it), tokens.text(&file, it).to_string()));
    Some(words.collect())
}

fn read_binders(file: &str, stack: StackBudget) -> Option<Vec<String>> {
    let tokens = layout(file, lex(file).ok()?).ok()?;
    let tree = parse(file, &tokens, stack).ok()?;
    let spelling = |token: &TokIx| tokens.text(file, *token);

    let Decl::Def { body, .. } = tree.decl(*tree.file.first()?) else {
        return None;
    };
    let mut term = tree.expr(*body);
    while let Expr::Seq(items) = term
        && let [Item::Paren { inner, .. } | Item::Tail(inner)] = &items[..]
    {
        term = tree.expr(*inner);
    }

    let Expr::Lam { binders, .. } = term else {
        return None;
    };
    let names = binders.iter().flat_map(|binder| match binder {
        LamBinder::Name(name) | LamBinder::Underscore(name) => vec![spelling(name)],
        LamBinder::Typed(typed) => typed.names.iter().map(spelling).collect(),
        _ => vec![""],
    });
    Some(names.map(String::from).collect())
}

fn read_arguments(file: &str, head: &str, index: usize, stack: StackBudget) -> Option<Vec<String>> {
    let tokens = layout(file, lex(file).ok()?).ok()?;
    let tree = parse(file, &tokens, stack).ok()?;
    let span = |token: TokIx| Some(tokens.toks.get(token.0 as usize)?.span);

    // Anything but a name keeps its column, so that its lines still line up.
    let text_of = |item: &Item| {
        if let Item::Name(name) | Item::Underscore(name) = item {
            return Some(tokens.text(file, *name).to_string());
        }
        let (first, last) = tree.item_toks(item);
        let (before, text) = file
            .get(..span(last)?.end as usize)?
            .split_at_checked(span(first)?.start as usize)?;
        let column = before.chars().rev().take_while(|it| *it != '\n').count();
        Some(" ".repeat(column) + text)
    };

    let (part, longer) = (outer_part(head), format!(".{head}"));
    let is_head = |name: &str| match part {
        Some(first) if head.ends_with('.') => name.split(['.', '-']).next() == Some(first),
        Some(last) => name == last || name.ends_with(head),
        None => name == head || head.contains('.') && name.ends_with(&longer),
    };

    let patterns = patterns_in(&tree);
    let ends_a_pattern = |first: TokIx, last: TokIx| {
        let around = patterns.iter().find(|it| it.contains(&first.0));
        around.is_some_and(|pattern| {
            let mut after = (last.0 + 1..=*pattern.end()).map(|it| tokens.text(file, TokIx(it)));
            after.find(|it| *it != ")").is_none_or(|it| it == ",")
        })
    };

    let (mut found, mut heads) = (Vec::new(), BTreeSet::new());
    for expr in tree.exprs() {
        let Expr::Seq(items) = expr else { continue };
        let Some(end) = items.last().map(|it| tree.item_toks(it).1) else {
            continue;
        };

        // `f {l}` gives a level, and no argument.
        let mut rest = items
            .iter()
            .filter(|item| !matches!(item, Item::Levels { .. }));
        while let Some(item) = rest.next() {
            if let Item::Name(name) | Item::QName(name) = item
                && is_head(tokens.text(file, *name))
            {
                heads.insert(name.0);
                if part.is_some() {
                    let mark = if ends_a_pattern(*name, end) { "↦" } else { "" };
                    found.extend([tokens.text(file, *name), mark].map(String::from));
                }
                found.push(
                    rest.clone()
                        .nth(index)
                        .and_then(text_of)
                        .unwrap_or_default(),
                );
            }
        }
    }

    let all = 0..tokens.toks.len() as u32;
    let elsewhere = all.filter(|it| part.is_some() && !heads.contains(it));
    for name in elsewhere.map(|it| tokens.text(file, TokIx(it))) {
        if is_head(name) {
            found.extend([name, "", ""].map(String::from));
        }
    }
    Some(found)
}

/// The tokens of each case's left side.
fn patterns_in(tree: &Cst) -> Vec<RangeInclusive<u32>> {
    let mut found = Vec::new();
    for expr in tree.exprs() {
        let Expr::Seq(items) = expr else { continue };
        for item in items.iter() {
            if let Item::Elim { cases, .. } = item {
                let sides = cases.cases.iter().map(|it| tree.expr_toks(it.lhs));
                found.extend(sides.map(|(first, last)| first.0..=last.0));
            }
        }
    }
    found
}

/// The tokens of each part of a tuple's or a record's pattern in a `let`, a λ or a `do`. A binder that is
/// only a name has none, and neither has a type.
fn parts_in(tree: &Cst) -> Vec<RangeInclusive<u32>> {
    let (mut binders, mut lets, mut parts) = (Vec::new(), Vec::new(), Vec::new());
    for expr in tree.exprs() {
        match expr {
            Expr::Lam { binders: list, .. } => binders.extend(list),
            Expr::Let { lhs, .. } => lets.push(lhs),
            Expr::Do(block) => {
                for statement in &block.items {
                    match statement {
                        Stmt::Bind { binder, .. } => binders.push(binder),
                        Stmt::Let { lhs, .. } => lets.push(lhs),
                        Stmt::Expr(_) => {}
                    }
                }
            }
            _ => {}
        }
    }

    // Each kind is listed, so that a new one has to be placed.
    for binder in binders {
        match binder {
            LamBinder::Tuple { elems, .. } => parts.extend(elems.iter().copied()),
            LamBinder::Record { fields, .. } => parts.extend(fields.iter().map(|it| it.val)),
            LamBinder::Annotated { pat, .. } => parts.extend(pat.parts()),
            LamBinder::Name(_)
            | LamBinder::Underscore(_)
            | LamBinder::Implicit { .. }
            | LamBinder::Typed(_) => {}
        }
    }
    for lhs in lets {
        match lhs {
            LetLhs::Tuple { elems, .. } => parts.extend(elems.iter().copied()),
            LetLhs::Record { fields, .. } => parts.extend(fields.iter().map(|it| it.val)),
            LetLhs::Name(_) | LetLhs::Instance(_) => {}
        }
    }

    let tokens = parts.into_iter().map(|it| tree.expr_toks(it));
    tokens.map(|(first, last)| first.0..=last.0).collect()
}
