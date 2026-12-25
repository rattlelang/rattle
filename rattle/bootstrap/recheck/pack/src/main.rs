// Copyright 2026 Rattle contributors
// SPDX-License-Identifier: Apache-2.0

//! `pack OUTPUT FINAL MADE... -- CACHE...`: cuts a proof down to what a recipient needs.
//!
//! FINAL is the core text of the last statement. MADE are the folders of checked files that a recipient makes for
//! themselves, the last of them that of the claim, and CACHE are the prover's. OUTPUT, a new folder, gets a checked file
//! for each module that has an item which FINAL or the claim reaches and MADE lacks, with only those items.
//!
//! Nobody has to trust this. If it leaves something out or changes it, the recipient's check fails.
//!
//! The items' own bytes stay as they are. What they refer to by number, in the file's tables of strings, levels and
//! references, keeps its number, and an entry that is no longer used becomes a short one.

#![forbid(unsafe_code)]

use antt_bytes::checksum::Xxh64;
use antt_bytes::items::{MAGIC, itag, rtag, tag::*};
use antt_bytes::wire::{Bytes, put};
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::ops::Range;
use std::path::{Path, PathBuf};
use std::rc::Rc;

type Error = Box<dyn std::error::Error>;

/// The numbers of the table entries that an item uses.
#[derive(Default)]
struct Uses {
    strings: BTreeSet<u32>,
    levels: BTreeSet<u32>,
    references: BTreeSet<u32>,
    /// the names that it declares, but for a constructor's
    declares: Vec<u32>,
}

type Read = Option<()>;

/// A walk over an item, which notes what it uses. The layout is in antt-bytes, `items.rs` and `straight.rs`.
struct Walk<'a, 'b>(&'b mut Bytes<'a>, Uses);

impl Walk<'_, '_> {
    fn string(&mut self) -> Read {
        self.1.strings.insert(self.0.small()?);
        Some(())
    }

    fn level(&mut self) -> Read {
        self.1.levels.insert(self.0.small()?);
        Some(())
    }

    fn reference(&mut self) -> Read {
        self.1.references.insert(self.0.small()?);
        Some(())
    }

    fn declared(&mut self) -> Read {
        let name = self.0.small()?;
        self.1.strings.insert(name);
        self.1.declares.push(name);
        Some(())
    }

    fn skip(&mut self, count: u32) -> Read {
        (0..count).try_for_each(|_| self.0.small().map(drop))
    }

    fn list(&mut self, mut one: impl FnMut(&mut Self) -> Read) -> Read {
        let count = self.0.small()?;
        (0..count).try_for_each(|_| one(self))
    }

    fn node(&mut self) -> Read {
        match self.0.byte()? & !OWN {
            VAR => self.skip(1),
            TYPE => self.level(),
            COFSYM => self.reference(),
            DEF | DATATY | ELIM | PATHCON | RECORDTY => self.reference().and_then(|()| self.list(Self::level)),
            CON => self.reference().and_then(|()| self.list(|it| it.skip(1))),
            RECTY | REC => self.list(|it| it.string().and_then(|()| it.skip(1))),
            PROJ => self.skip(1).and_then(|()| self.string()),
            LIT => self.string().and_then(|()| self.0.bytes().map(drop)),
            LAM | BIND | ILAM | CLAM | EXT | EXTLAM => self.string().and_then(|()| self.skip(1)),
            PI => self.string().and_then(|()| self.skip(2)),
            LET => self.string().and_then(|()| self.skip(3)),
            ITYPE | I0 | I1 | COFTYPE | COFTOP | COFBOT | PRF => Some(()),
            PRFTYPE | INS | OUTS => self.skip(1),
            APP | THE | COFEQ | COFAND | COFOR | LAMP | EXTBODY => self.skip(2),
            SUBTY => self.skip(3),
            COE | FCOE | V => self.skip(4),
            EXTAPP | SYS | TCOE | SPEC | HCOM | VIN | VPROJ | BOX | CAP => self.list(|it| it.skip(1)),
            _ => None,
        }
    }

    fn telescope(&mut self) -> Read {
        self.list(|it| it.string().and_then(|()| it.skip(1)))
    }

    fn signature(&mut self, kind: u8) -> Read {
        if kind == itag::RECORD {
            self.declared()?;
        }
        self.list(Self::string)?;
        self.level()?;
        self.telescope()?;
        if kind == itag::RECORD {
            return self.telescope();
        }
        self.list(|it| it.declared().and_then(|()| it.telescope()))?;
        self.list(|it| {
            it.string()?;
            it.list(|it| {
                let kind = it.0.byte()?;
                it.string()?;
                if kind == itag::FIELD_EXT {
                    return it.skip(1);
                }
                it.telescope()?;
                it.skip(1)?;
                it.list(|it| it.skip(1))
            })?;
            it.skip(1)?;
            it.list(|it| it.skip(1))?;
            it.list(Self::string)?;
            let faces = it.0.small()?;
            it.skip(faces)?;
            it.skip(faces)
        })
    }

    fn item(&mut self) -> Read {
        let kind = self.0.byte()?;
        let is_definition = !matches!(kind, itag::DATA | itag::RECORD);
        if is_definition {
            self.declared()?;
            self.list(Self::string)?;
            self.skip(1)?;
        }
        let nodes = self.0.small()?;
        (0..nodes).try_for_each(|_| self.node())?;
        if is_definition {
            self.skip(1 + u32::from(matches!(kind, itag::DEF | itag::SYMBOL)))
        } else {
            self.signature(kind)
        }
    }
}

/// A checked file: its lines, and its items with the tables that they share.
struct File {
    bytes: Vec<u8>,
    lines: Vec<(String, String)>,
    strings: Vec<Range<usize>>,
    levels: Vec<Range<usize>>,
    references: Vec<(u8, u32, u32)>,
    items: Vec<(Range<usize>, Uses)>,
}

impl File {
    fn read(path: &Path) -> Result<File, Error> {
        let bytes = std::fs::read(path)?;
        File::parse(bytes).ok_or_else(|| format!("{path:?} is not a checked file that this can read").into())
    }

    fn parse(bytes: Vec<u8>) -> Option<File> {
        let (mut lines, mut at) = (Vec::new(), 0);
        while lines.last().is_none_or(|it: &(String, String)| it.0 != "body") {
            let end = at + bytes[at..].iter().position(|&it| it == b'\n')?;
            let line = std::str::from_utf8(bytes[at..end].strip_prefix(b"--@ ")?).ok()?;
            let (key, value) = line.split_once(' ').unwrap_or((line, ""));
            lines.push((key.into(), value.into()));
            at = end + 1;
        }
        let mut b = Bytes(bytes[at..].strip_prefix(MAGIC)?);
        let place = |b: &Bytes| bytes.len() - b.0.len();
        let count = b.small()?;
        let mut strings = Vec::new();
        for _ in 0..count {
            let text = b.bytes()?;
            strings.push(place(&b) - text.len()..place(&b));
        }
        let count = b.small()?;
        let mut levels = Vec::new();
        for _ in 0..count {
            let from = place(&b);
            b.number::<u64>()?;
            let summands = b.number::<u64>()?;
            (0..summands).try_for_each(|_| b.number::<u64>().and(b.number::<u64>()).map(drop))?;
            levels.push(from..place(&b));
        }
        let count = b.small()?;
        let mut references = Vec::new();
        for _ in 0..count {
            let (kind, first) = (b.byte()?, b.small()?);
            let has_two = matches!(kind, rtag::EXT_CON | rtag::LOCAL_SORT | rtag::LOCAL_CON);
            references.push((kind, first, if has_two { b.small()? } else { 0 }));
        }
        let count = b.small()?;
        let mut items = Vec::new();
        for _ in 0..count {
            let from = place(&b);
            let mut walk = Walk(&mut b, Uses::default());
            walk.item()?;
            let uses = walk.1;
            items.push((from..place(&b), uses));
        }
        Some(File { lines, strings, levels, references, items, bytes })
    }

    fn string(&self, number: u32) -> &str {
        std::str::from_utf8(&self.bytes[self.strings[number as usize].clone()]).unwrap_or_default()
    }

    /// The file with only these items.
    fn cut(&self, keep: &BTreeSet<usize>) -> Result<Vec<u8>, Error> {
        let kept = || keep.iter().map(|&at| &self.items[at]);
        let mut references = BTreeSet::from_iter(kept().flat_map(|it| it.1.references.iter().copied()));
        references.retain(|&it| (it as usize) < self.references.len());
        let mut strings = BTreeSet::from_iter(kept().flat_map(|it| it.1.strings.iter().copied()));
        for &it in &references {
            let (kind, first, second) = self.references[it as usize];
            if kind <= rtag::EXT_RECORD {
                strings.insert(first);
            }
            if kind == rtag::EXT_CON {
                strings.insert(second);
            }
        }
        let levels = BTreeSet::from_iter(kept().flat_map(|it| it.1.levels.iter().copied()));
        let place = |item: u32| keep.iter().position(|&it| it == item as usize);

        let mut body = MAGIC.to_vec();
        let until = |used: &BTreeSet<u32>| used.last().map_or(0, |it| it + 1);
        put(&mut body, until(&strings));
        for it in 0..until(&strings) {
            let text = if strings.contains(&it) { self.string(it).as_bytes() } else { b"" };
            put(&mut body, text.len() as u64);
            body.extend(text);
        }
        put(&mut body, until(&levels));
        for it in 0..until(&levels) {
            let level: &[u8] = if levels.contains(&it) { &self.bytes[self.levels[it as usize].clone()] } else { &[0, 0] };
            body.extend(level);
        }
        put(&mut body, until(&references));
        let mut filler = None;
        for it in 0..until(&references) {
            // An unused entry repeats a used one, since each has to name something.
            let used = references.contains(&it).then_some(it);
            let it = used.or(filler).or(references.first().copied()).ok_or("no reference")?;
            filler = Some(it);
            let (kind, mut first, second) = self.references[it as usize];
            if kind >= rtag::LOCAL_DEF {
                first = place(first).ok_or("an item that is left out is used")? as u32;
            }
            body.push(kind);
            put(&mut body, first);
            if matches!(kind, rtag::EXT_CON | rtag::LOCAL_SORT | rtag::LOCAL_CON) {
                put(&mut body, second);
            }
        }
        put(&mut body, keep.len() as u64);
        kept().for_each(|it| body.extend(&self.bytes[it.0.clone()]));

        let mut lines = Vec::<String>::new();
        for (key, value) in &self.lines {
            let value = match key.as_str() {
                "holes" if value != "[]" => return Err("a module has holes".into()),
                "skipped" | "refused" | "part" => return Err(format!("a module has a line {key}").into()),
                "antt-checked" | "kernel" | "module" | "library" | "source" | "content" | "exports" | "limits" | "natives"
                | "holes" | "axioms" | "rests-on" | "declarations" | "notes" => value.clone(),
                "items" => keep.len().to_string(),
                "shows" | "directory" => "0".into(),
                "reads" => "incomplete".into(),
                // a sum of the lines above it, which `antt print` asks for
                "head" => {
                    let mut sum = Xxh64::new();
                    lines.iter().for_each(|it| sum.update(it.as_bytes()));
                    format!("xxh64:{:016x}", sum.finish())
                }
                "interface" => r#"{"globals":[]}"#.into(),
                _ => continue,
            };
            lines.push(format!("--@ {key} {value}\n"));
        }
        let last = format!("--@ body {}\n", body.len());
        let mut sum = Xxh64::new();
        lines.iter().chain([&last]).for_each(|it| sum.update(it.as_bytes()));
        sum.update(&body);
        let mut out = lines.concat().into_bytes();
        out.extend(format!("--@ digest xxh64:{:016x}\n{last}", sum.finish()).bytes());
        out.extend(body);
        Ok(out)
    }
}

/// The name and the path of each module in a folder of checked files. A long name is only in its file.
fn modules(folder: &str) -> Result<Vec<(String, PathBuf)>, Error> {
    let mut all = Vec::new();
    for (at, is_long) in [(Path::new(folder).to_path_buf(), false), (Path::new(folder).join("long"), true)] {
        if is_long && !at.is_dir() {
            continue;
        }
        for file in at.read_dir()? {
            let path = file?.path();
            let Some(name) = path.file_name().and_then(|it| it.to_str()?.strip_suffix(".oantt")) else { continue };
            let mut name = name.to_string();
            if is_long {
                let file = File::read(&path)?;
                name = file.lines.into_iter().find(|it| it.0 == "module").ok_or("no module line")?.1;
            }
            all.push((name, path));
        }
    }
    all.sort();
    Ok(all)
}

fn main() -> Result<(), Error> {
    let arguments = Vec::from_iter(std::env::args().skip(1));
    let middle = arguments.iter().position(|it| it == "--").filter(|&it| it >= 2);
    let middle = middle.ok_or("usage: pack OUTPUT FINAL MADE... -- CACHE...")?;
    let mut made = BTreeSet::new();
    for folder in &arguments[2..middle] {
        made.extend(modules(folder)?.into_iter().map(|it| it.0));
    }
    let mut paths = BTreeMap::<_, Vec<_>>::new();
    for folder in &arguments[middle + 1..] {
        for (name, path) in modules(folder)?.into_iter().filter(|it| !made.contains(&it.0)) {
            paths.entry(name).or_default().push(path);
        }
    }

    // A module can have several files, of which one has fewer items. The first copy of an item is taken.
    let mut files = Vec::<(Rc<str>, File, BTreeSet<usize>)>::new();
    let (mut owner, mut opened) = (HashMap::<String, (usize, usize)>::new(), BTreeSet::new());
    let text = std::fs::read_to_string(&arguments[1])?;
    let mut pending = Vec::from_iter(text.split('"').skip(1).step_by(2).map(String::from));
    for (_, path) in modules(&arguments[middle - 1])? {
        let file = File::read(&path)?;
        let named = file.references.iter().filter(|it| it.0 <= rtag::EXT_RECORD);
        pending.extend(named.map(|it| file.string(it.1).to_string()));
    }
    while let Some(name) = pending.pop() {
        if !owner.contains_key(&name) {
            let mut module = &name[..];
            while !paths.contains_key(module) && !made.contains(module) {
                let Some((before, _)) = module.rsplit_once('.') else { break };
                module = before;
            }
            if !paths.contains_key(module) || !opened.insert(module.to_string()) {
                continue;
            }
            for path in &paths[module] {
                let file = File::read(path)?;
                for (at, item) in file.items.iter().enumerate() {
                    for &it in &item.1.declares {
                        owner.entry(file.string(it).into()).or_insert((files.len(), at));
                    }
                }
                files.push((module.into(), file, BTreeSet::new()));
            }
        }
        let Some(&(file, item)) = owner.get(&name) else { continue };
        let (_, file, keep) = &mut files[file];
        if !keep.insert(item) {
            continue;
        }
        for &it in &file.items[item].1.references {
            let (kind, first, _) = file.references[it as usize];
            if kind >= rtag::LOCAL_DEF {
                let other = &file.items[first as usize].1;
                pending.extend(other.declares.first().map(|&it| file.string(it).to_string()));
            } else {
                pending.push(file.string(first).into());
            }
        }
    }

    std::fs::create_dir(&arguments[0])?;
    let (mut kept, mut written, mut bytes) = (0, BTreeSet::new(), 0);
    let all = files.iter().map(|it| it.1.items.len()).sum::<usize>();
    for (module, file, keep) in files.iter().filter(|it| !it.2.is_empty()) {
        if !written.insert(module) {
            return Err(format!("the module {module} has two files that are both needed").into());
        }
        let cut = file.cut(keep).map_err(|e| format!("{module}: {e}"))?;
        // A name that is too long for a file is told by the module line alone.
        let name = if module.len() > 128 { format!("long-{}", written.len()) } else { module.to_string() };
        std::fs::write(Path::new(&arguments[0]).join(name + ".oantt"), &cut)?;
        (kept, bytes) = (kept + keep.len(), bytes + cut.len());
    }
    eprintln!(
        "kept {kept} of {all} items, in {} of {} modules, {} MB",
        written.len(),
        paths.len(),
        bytes / 1_000_000
    );
    Ok(())
}
