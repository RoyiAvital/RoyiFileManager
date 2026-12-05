//! Queries on a table, without Python (Done/FSPaneArch003.md): the Name order
//! of a built table, the sort by any field, filters, name lookup, equality and
//! reconciliation, with pairing by name (Done/FSPaneArch004.md). python_table.rs
//! converts arguments and results.

use crate::keys::{lower_into, Scratch};
use crate::pipeline::{append_key, threads};
use crate::segment::{Segment, Table, Text, Texts, MAX_UNITS, MISSING, SEG, SEG_SHIFT};
use crate::sort::{Ordered, Sorter};
use crate::unicode::LATIN1_LOWER;
use crate::Failure;
use std::borrow::Borrow;
use std::cmp::Ordering;
use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
use std::sync::Arc;

/// A provider column: one value type, with `None` anywhere.
pub enum Extra {
    /// Every value is `None`: the column has no type.
    Missing,
    Int(Vec<Option<i64>>),
    Float(Vec<Option<f64>>),
    Bool(Vec<Option<bool>>),
    /// The texts, empty where `missing` is set.
    Text(Texts, Vec<bool>),
}

impl Extra {
    fn same(&self, other: &Extra) -> bool {
        match (self, other) {
            (Extra::Missing, Extra::Missing) => true,
            (Extra::Int(a), Extra::Int(b)) => a == b,
            (Extra::Float(a), Extra::Float(b)) => a == b,
            (Extra::Bool(a), Extra::Bool(b)) => a == b,
            (Extra::Text(a, x), Extra::Text(b, y)) => a.same(b) && x == y,
            _ => false,
        }
    }
}

/// What a sort orders by.
#[derive(Clone, Copy)]
pub enum Key {
    /// The display name, in natural order.
    Name,
    Size,
    Modified,
    Extra(usize),
}

pub fn vector<T>(capacity: usize) -> Result<Vec<T>, Failure> {
    let mut vector = Vec::new();
    vector.try_reserve_exact(capacity).map_err(|_| Failure::Memory)?;
    Ok(vector)
}

fn copy<T: Copy>(values: &[T]) -> Result<Vec<T>, Failure> {
    let mut result = vector(values.len())?;
    result.extend_from_slice(values);
    Ok(result)
}

/// The Name order of built segments: folders first, then the natural keys of
/// the display names (`labels`, else the names), ties in entry order. Up to
/// `threads()` workers build the keys, claiming segments in turn, as the scan's
/// key builders do.
pub fn name_order(segments: &[Arc<Segment>], labels: Option<&Texts>) -> Result<Ordered, Failure> {
    let claimed = AtomicUsize::new(0);
    let build = || -> Result<Sorter, Failure> {
        let (mut sorter, mut scratch) = (Sorter::default(), Scratch::default());
        loop {
            let index = claimed.fetch_add(1, Relaxed);
            let Some(segment) = segments.get(index) else { return Ok(sorter) };
            let base = index << SEG_SHIFT;
            sorter.add(index, &segment.is_dir, |local, bytes| {
                let text = match labels {
                    Some(labels) => labels.get(base + local),
                    None => segment.name(local),
                };
                append_key(text, &mut scratch, bytes)
            })?;
        }
    };
    let workers = threads().min(segments.len()).max(1);
    let built = std::thread::scope(|scope| {
        // A helper that cannot start leaves its segments to the others.
        let helpers: Vec<_> = (1..workers).filter_map(|_| std::thread::Builder::new().name("items-keys".into())
            .spawn_scoped(scope, &build).ok()).collect();
        let mut built = vec![build()];
        built.extend(helpers.into_iter()
            .map(|helper| helper.join().unwrap_or_else(|_| Err(Failure::Panic("key thread panicked".into())))));
        built
    });
    let builders = built.into_iter().collect::<Result<Vec<_>, _>>()?;
    Sorter::finish(&builders, threads())
}

/// hash_text's mixing of `bytes`, each word passed through `map` first.
#[inline(always)]
fn mix(mut hash: u64, bytes: &[u8], map: impl Fn(u64) -> u64) -> u64 {
    const K: u64 = 0x517c_c1b7_2722_0a95;
    let mut words = bytes.chunks_exact(8);
    for word in &mut words {
        hash = (hash.rotate_left(5) ^ map(u64::from_le_bytes(word.try_into().unwrap()))).wrapping_mul(K);
    }
    let mut tail = [0u8; 8];
    tail[..words.remainder().len()].copy_from_slice(words.remainder());
    hash = (hash.rotate_left(5) ^ map(u64::from_le_bytes(tail)) ^ (bytes.len() as u64).rotate_right(8)).wrapping_mul(K);
    hash ^ hash >> 29
}

/// A hash of a text's stored bytes: equal texts hash alike.
pub fn hash_text(text: Text<'_>) -> u64 {
    match text {
        Text::Latin1(bytes) => mix(0, bytes, |word| word),
        Text::Utf16(bytes) => mix(1, bytes, |word| word),
    }
}

/// The entries of `segments` by name hash, sorted.
pub fn name_index<S: Borrow<Segment>>(segments: &[S]) -> Result<Box<[(u64, u32)]>, Failure> {
    let mut index = vector(segments.iter().map(|segment| segment.borrow().names.len()).sum())?;
    for (number, segment) in segments.iter().enumerate() {
        let (segment, base) = (segment.borrow(), number << SEG_SHIFT);
        index.extend((0..segment.names.len()).map(|local| (hash_text(segment.name(local)), (base + local) as u32)));
    }
    index.sort_unstable();
    Ok(index.into_boxed_slice())
}

/// Whether two entries of a name index have the same name.
pub fn has_duplicates<S: Borrow<Segment>>(segments: &[S], index: &[(u64, u32)]) -> bool {
    let name = |entry: u32| segments[entry as usize >> SEG_SHIFT].borrow().name(entry as usize & (SEG - 1));
    index.iter().enumerate().any(|(position, &(hash, entry))| index[position + 1..].iter()
        .take_while(|&&(other, _)| other == hash).any(|&(_, other)| name(entry).same(&name(other))))
}

/// Numbers sort by value; -0.0 equals 0.0, as in Python. NaN never reaches a table.
struct Number(f64);

impl Number {
    fn new(value: f64) -> Number {
        Number(if value == 0.0 { 0.0 } else { value })
    }
}

impl PartialEq for Number {
    fn eq(&self, other: &Number) -> bool {
        self.cmp(other) == Ordering::Equal
    }
}

impl Eq for Number {}

impl PartialOrd for Number {
    fn partial_cmp(&self, other: &Number) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

impl Ord for Number {
    fn cmp(&self, other: &Number) -> Ordering {
        self.0.total_cmp(&other.0)
    }
}

/// Appends `group` (entries in Name order) sorted by `value` in the chosen
/// direction: equal values keep their order in the group, missing ones go last.
fn by_value<K: Ord>(group: &[u32], value: impl Fn(u32) -> Option<K>, ascending: bool, sorted: &mut Vec<u32>)
    -> Result<(), Failure> {
    let mut known = vector(group.len())?;
    let mut missing = Vec::new();
    for (position, &entry) in group.iter().enumerate() {
        match value(entry) {
            Some(key) => known.push((key, position as u32)),
            None => {
                missing.try_reserve(1).map_err(|_| Failure::Memory)?;
                missing.push(entry);
            }
        }
    }
    if ascending {
        known.sort_unstable_by(|a, b| a.0.cmp(&b.0).then(a.1.cmp(&b.1)));
    } else {
        known.sort_unstable_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));
    }
    sorted.extend(known.iter().map(|&(_, position)| group[position as usize]));
    sorted.extend_from_slice(&missing);
    Ok(())
}

impl Table {
    #[inline]
    fn size(&self, entry: u32) -> Option<i64> {
        let (segment, local) = self.segment(entry as usize);
        Some(segment.sizes[local]).filter(|&size| size != MISSING)
    }

    #[inline]
    fn modified(&self, entry: u32) -> Option<i64> {
        let (segment, local) = self.segment(entry as usize);
        Some(segment.modified[local]).filter(|&modified| modified != MISSING)
    }

    /// Every entry in display order for `key`: folders first in both
    /// directions, then values in the chosen direction with missing values
    /// last, equal values in ascending Name order. For Key::Size, files sort by
    /// their size and folders by `overlay` (computed folder sizes, None while
    /// unknown); a folder it does not list is unknown.
    pub fn sort(&self, key: Key, ascending: bool, overlay: &[(u32, Option<i64>)]) -> Result<Vec<u32>, Failure> {
        let ordered = &self.ordered;
        let (folders, files) = ordered.order.split_at(ordered.directories);
        let mut sorted = vector(self.count)?;
        match key {
            Key::Name => return if ascending { copy(&ordered.order) } else { ordered.descending() },
            Key::Size => {
                let mut known = copy(overlay)?;
                known.sort_unstable_by_key(|&(entry, _)| entry);
                let folder = |entry: u32| known.binary_search_by_key(&entry, |&(entry, _)| entry).ok()
                    .and_then(|position| known[position].1);
                by_value(folders, folder, ascending, &mut sorted)?;
                by_value(files, |entry| self.size(entry), ascending, &mut sorted)?;
            }
            Key::Modified => {
                for group in [folders, files] {
                    by_value(group, |entry| self.modified(entry), ascending, &mut sorted)?;
                }
            }
            Key::Extra(index) => {
                let extra = &self.extras[index];
                let (mut bytes, mut ends) = (Vec::new(), Vec::new());
                if let Extra::Text(texts, missing) = extra {
                    let mut scratch = Scratch::default();
                    ends.try_reserve_exact(self.count).map_err(|_| Failure::Memory)?;
                    for entry in 0..self.count {
                        if !missing[entry] {
                            append_key(texts.get(entry), &mut scratch, &mut bytes)?;
                        }
                        ends.push(bytes.len());
                    }
                }
                for group in [folders, files] {
                    match extra {
                        Extra::Missing => by_value(group, |_| None::<i64>, ascending, &mut sorted)?,
                        Extra::Int(values) => by_value(group, |entry| values[entry as usize], ascending, &mut sorted)?,
                        Extra::Float(values) => by_value(group, |entry| values[entry as usize].map(Number::new),
                            ascending, &mut sorted)?,
                        Extra::Bool(values) => by_value(group, |entry| values[entry as usize], ascending, &mut sorted)?,
                        Extra::Text(_, missing) => by_value(group, |entry| {
                            let entry = entry as usize;
                            let start = if entry == 0 { 0 } else { ends[entry - 1] };
                            (!missing[entry]).then(|| &bytes[start..ends[entry]])
                        }, ascending, &mut sorted)?,
                    }
                }
            }
        }
        Ok(sorted)
    }

    /// The entries of `order` whose attributes share no bit with `mask`, in
    /// that order. The caller checks that every entry exists.
    pub fn without_attributes(&self, order: &[u32], mask: u32) -> Result<Vec<u32>, Failure> {
        let mut kept = vector(order.len())?;
        kept.extend(order.iter().copied().filter(|&entry| self.attributes(entry as usize) & mask == 0));
        Ok(kept)
    }

    /// Entries by name hash, sorted: built on the first lookup, then kept.
    fn index(&self) -> Result<&[(u64, u32)], Failure> {
        if let Some(index) = self.index.get() {
            return Ok(index);
        }
        let index = name_index(&self.segments)?;
        Ok(self.index.get_or_init(|| index))
    }

    /// The entry named `name`, if any.
    pub fn find(&self, name: Text<'_>) -> Result<Option<u32>, Failure> {
        let index = self.index()?;
        let hash = hash_text(name);
        let start = index.partition_point(|&(other, _)| other < hash);
        Ok(index[start..].iter().take_while(|&&(other, _)| other == hash).map(|&(_, entry)| entry)
            .find(|&entry| self.name(entry as usize).same(&name)))
    }

    /// Whether both tables hold the same entries, labels and extras.
    pub fn same(&self, other: &Table) -> bool {
        self.count == other.count
            && self.segments.iter().zip(&other.segments).all(|(a, b)| Arc::ptr_eq(a, b) || a.same(b))
            && match (&self.labels, &other.labels) {
                (None, None) => true,
                (Some(a), Some(b)) => a.same(b),
                _ => false,
            }
            && self.extras.len() == other.extras.len()
            && self.extras.iter().zip(&other.extras).all(|(a, b)| a.same(b))
    }

    /// An entry's identity and creation time.
    #[inline]
    pub fn identity(&self, entry: usize) -> ([u8; 16], i64) {
        let (segment, local) = self.segment(entry);
        (segment.identities[local], segment.created[local])
    }

    /// Whether an entry's identity can carry state: a known identity with a
    /// known creation time.
    #[inline]
    fn verifiable(&self, entry: usize) -> bool {
        let (identity, created) = self.identity(entry);
        identity != UNKNOWN && created != MISSING
    }

    /// Whether some entry cannot carry state by its identity, so touched names
    /// matter to reconcile.
    pub fn has_unverifiable(&self) -> bool {
        (0..self.count).any(|entry| !self.verifiable(entry))
    }
}

const UNKNOWN: [u8; 16] = [0; 16];

/// Reusable buffers of `fold_hash`.
#[derive(Default)]
pub struct Folding {
    points: Vec<u32>,
    bytes: Vec<u8>,
}

/// A word of Latin-1 bytes, lower-cased: eight ASCII bytes at once (SWAR, as
/// keys::latin1_wtf8 does), else byte by byte.
#[inline(always)]
fn lower_word(word: u64) -> u64 {
    const HIGH: u64 = 0x8080_8080_8080_8080;
    if word & HIGH == 0 {
        let at_least = |byte: u8| word.wrapping_add(0x0101_0101_0101_0101 * (0x80 - byte) as u64) & HIGH;
        word | (at_least(b'A') & !at_least(b'Z' + 1)) >> 2
    } else {
        u64::from_le_bytes(word.to_le_bytes().map(|byte| LATIN1_LOWER[byte as usize]))
    }
}

/// The hash of a text's lower-case form: str.lower() per character, both
/// sigmas as σ (str.lower() picks one by context). A form within Latin-1
/// hashes alike whatever the text's storage, and comes with its length and
/// first character, which Touched's filters use.
fn fold_hash(text: Text<'_>, folding: &mut Folding) -> Result<(u64, Option<(usize, Option<u8>)>), Failure> {
    let Folding { points, bytes } = folding;
    let units = match text {
        Text::Latin1(name) => {
            return Ok((mix(0, name, lower_word), Some((name.len(), name.first().map(|&byte| LATIN1_LOWER[byte as usize])))));
        }
        Text::Utf16(units) => units,
    };
    points.clear();
    points.try_reserve(units.len() / 2 * 3).map_err(|_| Failure::Memory)?;
    let mut units = units.chunks_exact(2).map(|pair| u16::from_le_bytes([pair[0], pair[1]])).peekable();
    while let Some(unit) = units.next() {
        let mut code = unit as u32;
        if (0xD800..0xDC00).contains(&unit) {
            if let Some(low) = units.next_if(|low| (0xDC00..0xE000).contains(low)) {
                code = 0x10000 + ((code - 0xD800) << 10) + (low as u32 - 0xDC00);
            }
        }
        if code == 0x3A3 || code == 0x3C2 {
            points.push(0x3C3);
        } else {
            lower_into(code, points);
        }
    }
    bytes.clear();
    if points.iter().all(|&code| code < 256) {
        bytes.try_reserve(points.len()).map_err(|_| Failure::Memory)?;
        bytes.extend(points.iter().map(|&code| code as u8));
        return Ok((mix(0, bytes, lower_word), Some((bytes.len(), bytes.first().copied()))));
    }
    bytes.try_reserve(points.len() * 4).map_err(|_| Failure::Memory)?;
    for &code in points.iter() {
        bytes.extend_from_slice(&code.to_le_bytes());
    }
    Ok((mix(1, bytes, |word| word), None))
}

/// The names the application changed since a refresh's previous listing
/// (Done/FSPaneArch004.md), as hashes of their lower-case forms: a touched
/// name also hides its case variants, and a rare hash collision hides another
/// name too (the safe side: a mark is dropped, never kept).
pub struct Touched {
    /// Open addressing over the hashes, 0 marking a free slot (`zero` holds a
    /// hash of 0): a lookup takes about one probe. std's hashed sets seed from
    /// the OS, an import the crate does not allow.
    slots: Vec<u64>,
    zero: bool,
    /// 64 - log2(slots): a slot is the top bits of the hash times FIBONACCI,
    /// so hashes that differ only in low bits spread.
    shift: u32,
    /// The lengths and first characters of the lower-case forms within
    /// Latin-1: a Latin-1 name matching neither is never hashed.
    lengths: Box<[u64; MAX_UNITS / 64 + 1]>,
    first: [bool; 256],
    folding: Folding,
}

impl Touched {
    pub fn new() -> Touched {
        Touched { slots: Vec::new(), zero: false, shift: 63, lengths: Box::new([0; MAX_UNITS / 64 + 1]),
            first: [false; 256], folding: Folding::default() }
    }

    /// Adds a name; `seal` must follow the last one.
    pub fn insert(&mut self, name: Text<'_>) -> Result<(), Failure> {
        let (hash, latin1) = fold_hash(name, &mut self.folding)?;
        self.slots.try_reserve(1).map_err(|_| Failure::Memory)?;
        self.slots.push(hash);
        if let Some((length, first)) = latin1.filter(|&(length, _)| length <= MAX_UNITS) {
            self.lengths[length / 64] |= 1 << (length % 64);
            if let Some(first) = first {
                self.first[first as usize] = true;
            }
        }
        Ok(())
    }

    /// Turns the inserted hashes into the table, at most half full.
    pub fn seal(&mut self) -> Result<(), Failure> {
        let hashes = std::mem::take(&mut self.slots);
        if hashes.is_empty() {
            return Ok(());
        }
        let size = (hashes.len() * 2).next_power_of_two();
        self.shift = 64 - size.trailing_zeros();
        let mut slots = vector(size)?;
        slots.resize(size, 0);
        for hash in hashes {
            if hash == 0 {
                self.zero = true;
                continue;
            }
            let mut slot = self.slot(hash);
            while slots[slot] != 0 && slots[slot] != hash {
                slot = (slot + 1) & (size - 1);
            }
            slots[slot] = hash;
        }
        self.slots = slots;
        Ok(())
    }

    #[inline]
    fn slot(&self, hash: u64) -> usize {
        const FIBONACCI: u64 = 0x9E37_79B9_7F4A_7C15;
        (hash.wrapping_mul(FIBONACCI) >> self.shift) as usize
    }

    fn holds(&self, hash: u64) -> bool {
        if hash == 0 {
            return self.zero;
        }
        let mask = self.slots.len() - 1;
        let mut slot = self.slot(hash);
        loop {
            match self.slots[slot] {
                0 => return false,
                other if other == hash => return true,
                _ => slot = (slot + 1) & mask,
            }
        }
    }

    fn contains(&self, name: Text<'_>, folding: &mut Folding) -> Result<bool, Failure> {
        // Empty only without names: a sealed table has at least two slots.
        if self.slots.is_empty() {
            return Ok(false);
        }
        let hash = match name {
            Text::Latin1(bytes) => {
                let first = bytes.first().map_or(0, |&byte| LATIN1_LOWER[byte as usize]);
                if !self.first[first as usize] || self.lengths[bytes.len() / 64] & 1 << (bytes.len() % 64) == 0 {
                    return Ok(false);
                }
                mix(0, bytes, lower_word)
            }
            Text::Utf16(_) => fold_hash(name, folding)?.0,
        };
        Ok(self.holds(hash))
    }
}

/// A creation time that can tell two files apart: 0 is the unknown value of a
/// built listing.
#[inline]
fn dated(created: i64) -> bool {
    created != MISSING && created != 0
}

/// Whether previous entry `entry`, without a verifiable identity, may pair
/// with `target` of the same name (D1): the same kind, a size and a
/// modification time known on both sides and equal, and the creation time and
/// identity equal where both sides know them.
fn same_values(previous: &Table, entry: usize, current: &Table, target: usize) -> bool {
    let (a, b) = (previous.values(entry), current.values(target));
    a.is_dir == b.is_dir
        && a.size != MISSING && a.size == b.size
        && a.modified != MISSING && a.modified == b.modified
        && (!dated(a.created) || !dated(b.created) || a.created == b.created)
        && (a.identity == UNKNOWN || b.identity == UNKNOWN || a.identity == b.identity)
}

/// Finds the current entry named like a previous one: first at the previous
/// index shifted by the last offset found, so an insertion or a removal costs
/// a lookup by name at the change, not at every entry after it. The first few
/// lookups compare every name instead of building the name index: one pass
/// (about 0.5 ms at 200,000 entries) costs less than the index (about 4.5 ms).
#[derive(Default)]
struct Locator {
    shift: isize,
    passes: usize,
}

const PASSES: usize = 4;

impl Locator {
    fn find(&mut self, current: &Table, same_names: bool, entry: usize, name: Text<'_>) -> Result<Option<u32>, Failure> {
        if same_names {
            return Ok(Some(entry as u32));
        }
        let guess = entry as isize + self.shift;
        if guess >= 0 && (guess as usize) < current.count && current.name(guess as usize).same(&name) {
            return Ok(Some(guess as u32));
        }
        let found = if self.passes < PASSES && current.index.get().is_none() {
            self.passes += 1;
            (0..current.count).find(|&other| current.name(other).same(&name)).map(|other| other as u32)
        } else {
            current.find(name)?
        };
        if let Some(found) = found {
            self.shift = found as isize - entry as isize;
        }
        Ok(found)
    }
}

/// `fman.listing.reconcile` on tables: the old-to-new entry pairs that may
/// carry state across a refresh, or None when every entry keeps its index. A
/// pair needs a verifiable identity and the same creation time; the same name
/// is tried first, then an identity unique on both sides. With `touched`, an
/// entry without a verifiable identity then pairs with the entry of its name
/// that no identity claimed, when `same_values` holds and the name is not
/// touched.
pub fn reconcile(previous: &Table, current: &Table, touched: Option<&Touched>)
    -> Result<Option<Vec<(u32, u32)>>, Failure> {
    let same_names = previous.count == current.count
        && previous.segments.iter().zip(&current.segments).all(|(a, b)| a.names.same(&b.names));
    let mut folding = Folding::default();
    if same_names && (0..previous.count).all(|entry| previous.identity(entry) == current.identity(entry)) {
        if (0..previous.count).all(|entry| previous.verifiable(entry)) {
            return Ok(None);
        }
        let mut result = vector(previous.count)?;
        for entry in 0..previous.count {
            let paired = previous.verifiable(entry) || match touched {
                Some(touched) => same_values(previous, entry, current, entry)
                    && !touched.contains(previous.name(entry), &mut folding)?,
                None => false,
            };
            if paired {
                result.push((entry as u32, entry as u32));
            }
        }
        return Ok(if result.len() == previous.count { None } else { Some(result) });
    }
    let mut result = vector(previous.count)?;
    let mut pending = Vec::new();
    let mut locator = Locator::default();
    for entry in 0..previous.count {
        if !previous.verifiable(entry) {
            continue;
        }
        let (identity, created) = previous.identity(entry);
        match locator.find(current, same_names, entry, previous.name(entry))? {
            Some(target) if current.identity(target as usize) == (identity, created) => {
                result.push((entry as u32, target));
            }
            _ => {
                pending.try_reserve(1).map_err(|_| Failure::Memory)?;
                pending.push((entry as u32, identity, created));
            }
        }
    }
    if !pending.is_empty() {
        pair_unique_identities(previous, current, &pending, &mut result)?;
    }
    if let Some(touched) = touched {
        let mut claimed = vector(current.count)?;
        claimed.resize(current.count, false);
        for &(_, target) in &result {
            claimed[target as usize] = true;
        }
        let mut locator = Locator::default();
        for entry in 0..previous.count {
            if previous.verifiable(entry) {
                continue;
            }
            let name = previous.name(entry);
            if let Some(target) = locator.find(current, same_names, entry, name)? {
                if !claimed[target as usize] && same_values(previous, entry, current, target as usize)
                    && !touched.contains(name, &mut folding)? {
                    result.push((entry as u32, target));
                }
            }
        }
    }
    // Every entry paired in place: the same as no change (a creation time that
    // became known, for example).
    if previous.count == current.count && result.len() == previous.count
        && result.iter().all(|&(old, new)| old == new) {
        return Ok(None);
    }
    Ok(Some(result))
}

/// Pairs each `pending` entry (verifiable, not found under its name) with the
/// only current entry of its identity, when that identity is unique on both
/// sides and the creation time matches.
fn pair_unique_identities(previous: &Table, current: &Table, pending: &[(u32, [u8; 16], i64)],
    result: &mut Vec<(u32, u32)>) -> Result<(), Failure> {
    // Per needed identity, sorted: its count in `previous` and its entry in
    // `current` (Some(None) once a second one appears).
    let mut needed: Vec<([u8; 16], usize, Option<Option<u32>>)> = vector(pending.len())?;
    needed.extend(pending.iter().map(|&(_, identity, _)| (identity, 0, None)));
    needed.sort_unstable_by_key(|&(identity, _, _)| identity);
    needed.dedup_by_key(|&mut (identity, _, _)| identity);
    let slot = |needed: &[([u8; 16], usize, Option<Option<u32>>)], identity: &[u8; 16]| {
        needed.binary_search_by_key(identity, |&(other, _, _)| other).ok()
    };
    for entry in 0..previous.count {
        if let Some(position) = slot(&needed, &previous.identity(entry).0) {
            needed[position].1 += 1;
        }
    }
    for entry in 0..current.count {
        if let Some(position) = slot(&needed, &current.identity(entry).0) {
            let found = &mut needed[position].2;
            *found = Some(if found.is_none() { Some(entry as u32) } else { None });
        }
    }
    for &(entry, identity, created) in pending {
        let position = slot(&needed, &identity).expect("every pending identity is needed");
        if let (_, 1, Some(Some(target))) = needed[position] {
            if current.identity(target as usize) == (identity, created) {
                result.push((entry, target));
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::segment::Values;

    /// Stored form of a test string: Latin-1 when every unit is below 256.
    fn stored(text: &str) -> (Vec<u8>, bool) {
        let units: Vec<u16> = text.encode_utf16().collect();
        if units.iter().all(|&unit| unit < 256) {
            (units.iter().map(|&unit| unit as u8).collect(), true)
        } else {
            (units.iter().flat_map(|unit| unit.to_le_bytes()).collect(), false)
        }
    }

    fn text(bytes: &(Vec<u8>, bool)) -> Text<'_> {
        if bytes.1 { Text::Latin1(&bytes.0) } else { Text::Utf16(&bytes.0) }
    }

    struct Entry<'a> {
        name: &'a str,
        is_dir: bool,
        size: i64,
        modified: i64,
        identity: u128,
        created: i64,
    }

    fn entry(name: &str) -> Entry<'_> {
        Entry { name, is_dir: false, size: MISSING, modified: MISSING, identity: 0, created: 0 }
    }

    fn table(entries: &[Entry<'_>], labels: Option<&[&str]>, extras: Vec<Extra>) -> Table {
        let mut segments = Vec::new();
        for chunk in entries.chunks(SEG) {
            let mut segment = Segment::new().unwrap();
            for entry in chunk {
                segment.names.push(text(&stored(entry.name))).unwrap();
                segment.push_values(&Values { is_dir: entry.is_dir, size: entry.size, modified: entry.modified,
                    created: entry.created, attributes: 0, identity: entry.identity.to_le_bytes() });
            }
            segments.push(Arc::new(segment));
        }
        let labels = labels.map(|labels| {
            let mut texts = Texts::default();
            for label in labels {
                texts.push(text(&stored(label))).unwrap();
            }
            texts
        });
        let ordered = name_order(&segments, labels.as_ref()).unwrap();
        Table::new(segments, None, ordered, labels, extras)
    }

    fn names(table: &Table, order: &[u32]) -> Vec<String> {
        order.iter().map(|&entry| match table.name(entry as usize) {
            Text::Latin1(bytes) => bytes.iter().map(|&byte| byte as char).collect(),
            Text::Utf16(bytes) => String::from_utf16(&bytes.chunks_exact(2)
                .map(|pair| u16::from_le_bytes([pair[0], pair[1]])).collect::<Vec<_>>()).unwrap(),
        }).collect()
    }

    #[test]
    fn name_order_reads_labels_and_puts_folders_first() {
        let entries = [entry("b"), Entry { is_dir: true, ..entry("z") }, entry("a")];
        let plain = table(&entries, None, Vec::new());
        assert_eq!(names(&plain, &plain.sort(Key::Name, true, &[]).unwrap()), ["z", "a", "b"]);
        assert_eq!(names(&plain, &plain.sort(Key::Name, false, &[]).unwrap()), ["z", "b", "a"]);
        let labelled = table(&entries, Some(&["file10", "folder", "File9"]), Vec::new());
        assert_eq!(names(&labelled, &labelled.sort(Key::Name, true, &[]).unwrap()), ["z", "a", "b"]);
    }

    #[test]
    fn values_sort_with_missing_last_and_ties_in_name_order() {
        let entries = [
            Entry { size: 5, modified: 30, ..entry("e") },
            Entry { size: 1, modified: MISSING, ..entry("d") },
            Entry { size: MISSING, modified: 10, ..entry("c") },
            Entry { size: 5, modified: 20, ..entry("b") },
            Entry { is_dir: true, size: 0, ..entry("y") },
            Entry { is_dir: true, size: 0, ..entry("x") },
        ];
        let table = table(&entries, None, Vec::new());
        let sorted = |key, ascending, overlay: &[(u32, Option<i64>)]| names(&table, &table.sort(key, ascending, overlay).unwrap());
        assert_eq!(sorted(Key::Size, true, &[]), ["x", "y", "d", "b", "e", "c"]);
        assert_eq!(sorted(Key::Size, false, &[]), ["x", "y", "b", "e", "d", "c"]);
        assert_eq!(sorted(Key::Modified, true, &[]), ["x", "y", "c", "b", "e", "d"]);
        assert_eq!(sorted(Key::Modified, false, &[]), ["x", "y", "e", "b", "c", "d"]);
        // Folder sizes from the overlay: x unknown, y 7.
        assert_eq!(sorted(Key::Size, true, &[(5, None), (4, Some(7))]), ["y", "x", "d", "b", "e", "c"]);
        assert_eq!(sorted(Key::Size, false, &[(4, Some(7)), (5, None)]), ["y", "x", "b", "e", "d", "c"]);
    }

    #[test]
    fn extras_sort_by_type() {
        let entries = [entry("a"), entry("b"), entry("c"), entry("d")];
        let mut paths = Texts::default();
        for path in ["x10", "", "X9", "y"] {
            paths.push(text(&stored(path))).unwrap();
        }
        let table = table(&entries, None, vec![
            Extra::Int(vec![Some(3), None, Some(-1), Some(3)]),
            Extra::Float(vec![Some(0.0), Some(-0.0), Some(-1.5), None]),
            Extra::Bool(vec![Some(true), Some(false), None, Some(false)]),
            Extra::Text(paths, vec![false, true, false, false]),
            Extra::Missing,
        ]);
        let sorted = |index, ascending| names(&table, &table.sort(Key::Extra(index), ascending, &[]).unwrap());
        assert_eq!(sorted(0, true), ["c", "a", "d", "b"]);
        assert_eq!(sorted(0, false), ["a", "d", "c", "b"]);
        assert_eq!(sorted(1, true), ["c", "a", "b", "d"]);
        assert_eq!(sorted(2, true), ["b", "d", "a", "c"]);
        assert_eq!(sorted(3, true), ["c", "a", "d", "b"]);
        assert_eq!(sorted(3, false), ["d", "a", "c", "b"]);
        assert_eq!(sorted(4, false), ["a", "b", "c", "d"]);
    }

    #[test]
    fn find_duplicates_and_equality() {
        let many: Vec<String> = (0..SEG + 10).map(|index| format!("n{index} \u{3a3}{}", index % 3)).collect();
        let entries: Vec<Entry<'_>> = many.iter().map(|name| entry(name)).collect();
        let first = table(&entries, None, Vec::new());
        assert!(!has_duplicates(&first.segments, &name_index(&first.segments).unwrap()));
        let wanted = stored(&many[SEG + 3]);
        assert_eq!(first.find(text(&wanted)).unwrap(), Some((SEG + 3) as u32));
        assert_eq!(first.find(text(&stored("missing"))).unwrap(), None);
        assert!(first.same(&table(&entries, None, Vec::new())));
        assert!(!first.same(&table(&entries, Some(&many.iter().map(String::as_str).collect::<Vec<_>>()), Vec::new())));
        let mut twice = entries;
        twice.push(entry(&many[7]));
        let twice = table(&twice, None, Vec::new());
        assert!(has_duplicates(&twice.segments, &name_index(&twice.segments).unwrap()));
    }

    #[test]
    fn reconcile_follows_names_then_unique_identities() {
        let with = |name, identity, created| Entry { identity, created, ..entry(name) };
        let previous = table(&[with("first", 1, 5), with("second", 2, 5)], None, Vec::new());
        // Renamed and swapped: matched by identity.
        let current = table(&[with("second", 2, 5), with("renamed", 1, 5)], None, Vec::new());
        assert_eq!(reconcile(&previous, &current, None).unwrap(), Some(vec![(1, 0), (0, 1)]));
        // A replacement (other creation time) does not match.
        let replaced = table(&[with("first", 1, 6), with("second", 2, 5)], None, Vec::new());
        assert_eq!(reconcile(&previous, &replaced, None).unwrap(), Some(vec![(1, 1)]));
        // Unchanged with every identity known: None; with an unknown one, the known ones.
        assert_eq!(reconcile(&previous, &previous, None).unwrap(), None);
        let unknown = table(&[with("first", 0, 5), with("second", 2, 5)], None, Vec::new());
        assert_eq!(reconcile(&unknown, &unknown, None).unwrap(), Some(vec![(1, 1)]));
        // Hardlinks: an identity twice on one side is ambiguous.
        let links = table(&[with("first", 1, 5), with("alias", 1, 5)], None, Vec::new());
        let renamed = table(&[with("first", 1, 5), with("renamed", 1, 5)], None, Vec::new());
        assert_eq!(reconcile(&links, &renamed, None).unwrap(), Some(vec![(0, 0)]));
        // An unknown creation time verifies nothing, renamed or under the same name;
        // a known 0 still does.
        let unset = table(&[with("first", 1, MISSING)], None, Vec::new());
        for name in ["first", "replacement"] {
            let replacement = table(&[with(name, 1, MISSING)], None, Vec::new());
            assert_eq!(reconcile(&unset, &replacement, None).unwrap(), Some(vec![]));
        }
        let zero = table(&[with("first", 1, 0)], None, Vec::new());
        assert_eq!(reconcile(&zero, &table(&[with("added", 2, 5), with("renamed", 1, 0)], None, Vec::new()), None)
            .unwrap(), Some(vec![(0, 1)]));
    }

    fn touched(names: &[&str]) -> Touched {
        let mut touched = Touched::new();
        for name in names {
            touched.insert(text(&stored(name))).unwrap();
        }
        touched.seal().unwrap();
        touched
    }

    #[test]
    fn reconcile_pairs_untouched_names_by_their_values() {
        let file = |name, size, modified| Entry { size, modified, ..entry(name) };
        let previous = table(&[file("a", 1, 10), file("R\u{e9}sum\u{e9}.TXT", 2, 20), file("\u{3a9}mega", 3, 30),
            Entry { is_dir: true, ..file("folder", 0, 40) }], None, Vec::new());
        // Another order and an added entry: the general path.
        let current = table(&[file("new", 9, 90), Entry { is_dir: true, ..file("folder", 0, 40) }, file("\u{3a9}mega", 3, 30),
            file("R\u{e9}sum\u{e9}.TXT", 2, 20), file("a", 1, 10)], None, Vec::new());
        assert_eq!(reconcile(&previous, &current, None).unwrap(), Some(vec![]));
        assert_eq!(reconcile(&previous, &current, Some(&touched(&[]))).unwrap(),
            Some(vec![(0, 4), (1, 3), (2, 2), (3, 1)]));
        // Touched names hide their case variants, Latin-1 and UTF-16 alike.
        assert_eq!(reconcile(&previous, &current, Some(&touched(&["r\u{e9}sum\u{e9}.txt", "\u{3c9}MEGA"]))).unwrap(),
            Some(vec![(0, 4), (3, 1)]));
        // Any value that differs, or is unknown on both sides, keeps an entry unpaired.
        for (changed, values) in [("size", file("a", 5, 10)), ("time", file("a", 1, 11)),
            ("kind", Entry { is_dir: true, ..file("a", 1, 10) }), ("unknown size", file("a", MISSING, 10)),
            ("creation", Entry { created: 7, ..file("a", 1, 10) }),
            ("identity", Entry { identity: 4, created: MISSING, ..file("a", 1, 10) })] {
            let before = match changed {
                "unknown size" => table(&[file("a", MISSING, 10)], None, Vec::new()),
                "creation" => table(&[Entry { created: 6, ..file("a", 1, 10) }], None, Vec::new()),
                // A known identity without a creation time is not verifiable, so it pairs by name.
                "identity" => table(&[Entry { identity: 3, created: MISSING, ..file("a", 1, 10) }], None, Vec::new()),
                _ => table(&[file("a", 1, 10)], None, Vec::new()),
            };
            let after = table(&[values, file("b", 1, 1)], None, Vec::new());
            assert_eq!(reconcile(&before, &after, Some(&touched(&[]))).unwrap(), Some(vec![]), "{changed}");
        }
        // A creation time known on one side only, or a known one that matches, pairs.
        let dated = table(&[Entry { created: 6, ..file("a", 1, 10) }, file("b", 1, 1)], None, Vec::new());
        assert_eq!(reconcile(&table(&[file("a", 1, 10)], None, Vec::new()), &dated, Some(&touched(&[]))).unwrap(),
            Some(vec![(0, 0)]));
        // The same names in the same order: every entry in place is None, as without changes.
        assert_eq!(reconcile(&previous, &previous, Some(&touched(&[]))).unwrap(), None);
        assert_eq!(reconcile(&previous, &previous, Some(&touched(&["A"]))).unwrap(), Some(vec![(1, 1), (2, 2), (3, 3)]));
        // So is every entry paired in place on the general path: a creation time became known.
        let undated = table(&[file("a", 1, 10)], None, Vec::new());
        let known = table(&[Entry { created: 6, ..file("a", 1, 10) }], None, Vec::new());
        assert_eq!(reconcile(&undated, &known, Some(&touched(&[]))).unwrap(), None);
    }

    #[test]
    fn touched_names_hide_their_lower_case_forms_in_either_storage() {
        let names = touched(&["R\u{e9}SUM\u{c9}.txt", "\u{212a}elvin", "\u{39f}\u{394}\u{39f}\u{3a3}", "Long name 0123456789"]);
        let mut folding = Folding::default();
        let mut contains = |name: &str| names.contains(text(&stored(name)), &mut folding).unwrap();
        assert!(contains("r\u{e9}sum\u{e9}.TXT"));
        // A UTF-16 name whose lower-case form is Latin-1 matches that Latin-1 name.
        assert!(contains("kelvin"));
        // Both sigmas.
        assert!(contains("\u{3bf}\u{3b4}\u{3bf}\u{3c2}") && contains("\u{3bf}\u{3b4}\u{3bf}\u{3c3}"));
        assert!(contains("LONG NAME 0123456789"));
        assert!(!contains("Long name 123456789") && !contains("Long name 0123456788") && !contains("resume.txt"));
        // The eight-byte lower-casing agrees with the table for every byte.
        for byte in 0..=255u8 {
            for position in 0..8 {
                let mut word = *b"aZ09_.~\x7f";
                word[position] = byte;
                assert_eq!(lower_word(u64::from_le_bytes(word)).to_le_bytes(), word.map(|byte| LATIN1_LOWER[byte as usize]));
            }
        }
    }

    #[test]
    fn reconcile_by_name_never_takes_an_entry_an_identity_claimed() {
        let with = |name, identity, created| Entry { identity, created, size: 1, modified: 10, ..entry(name) };
        // "old" was renamed to "new" over an entry "new" without an identity.
        let previous = table(&[with("old", 1, 5), with("new", 0, 0)], None, Vec::new());
        let current = table(&[with("new", 1, 5)], None, Vec::new());
        assert_eq!(reconcile(&previous, &current, Some(&touched(&[]))).unwrap(), Some(vec![(0, 0)]));
    }

    /// cargo test --release bench_name_pairing -- --ignored --nocapture
    #[test]
    #[ignore]
    fn bench_name_pairing() {
        let names: Vec<String> = (0..200_000usize).map(|index| format!("Document_{index:08}.txt")).collect();
        let entries = |skip: usize| -> Vec<Entry<'_>> {
            names.iter().enumerate().filter(|&(index, _)| index != skip)
                .map(|(index, name)| Entry { size: index as i64, modified: 7, ..entry(name) }).collect()
        };
        let previous = table(&entries(usize::MAX), None, Vec::new());
        let one = touched(&["document_00000005.txt"]);
        // A full window of same-length names that start alike: no filter helps.
        let full_names: Vec<String> = (0..32_768usize).map(|index| format!("document_{index:08}.new")).collect();
        let full = touched(&full_names.iter().map(String::as_str).collect::<Vec<_>>());
        let verified = |skip: usize| -> Table {
            table(&names.iter().enumerate().filter(|&(index, _)| index != skip).map(|(index, name)|
                Entry { size: index as i64, modified: 7, identity: index as u128 + 1, created: 5, ..entry(name) })
                .collect::<Vec<_>>(), None, Vec::new())
        };
        let with_ids = verified(usize::MAX);
        for _ in 0..3 {
            // Fresh current tables: each refresh brings one without a name index.
            let (removed, with_ids_removed) = (table(&entries(100_000), None, Vec::new()), verified(100_000));
            let started = std::time::Instant::now();
            let general = reconcile(&previous, &removed, Some(&one)).unwrap().unwrap();
            let between = started.elapsed();
            let in_place = reconcile(&previous, &previous, Some(&one)).unwrap().unwrap();
            let third = started.elapsed();
            let by_ids = reconcile(&with_ids, &with_ids_removed, None).unwrap().unwrap();
            let fourth = started.elapsed();
            let full_window = reconcile(&previous, &previous, Some(&full)).unwrap();
            eprintln!("one removed: {:.1} ms ({} pairs); in place: {:.1} ms ({} pairs); by file IDs: {:.1} ms ({} pairs); \
                in place, 32,768 touched: {:.1} ms ({:?})",
                between.as_secs_f64() * 1e3, general.len(), (third - between).as_secs_f64() * 1e3,
                in_place.len(), (fourth - third).as_secs_f64() * 1e3, by_ids.len(),
                (started.elapsed() - fourth).as_secs_f64() * 1e3, full_window.map(|pairs| pairs.len()));
        }
    }

    /// cargo test --release bench_build_stages -- --ignored --nocapture
    #[test]
    #[ignore]
    fn bench_build_stages() {
        let names: Vec<String> = (0..200_000usize).map(|index| format!("!tmp_[draft]_backup_{:024x}_{:08}.{}",
            index.wrapping_mul(0x9E37_79B9_7F4A_7C15) as u128, index, if index % 2 == 0 { "jpg" } else { "txt" })).collect();
        let entries: Vec<Entry<'_>> = names.iter().map(|name| entry(name)).collect();
        for _ in 0..3 {
            let started = std::time::Instant::now();
            let mut segments = Vec::new();
            for chunk in entries.chunks(SEG) {
                let mut segment = Segment::with_capacity(chunk.len(), chunk.len() * 16).unwrap();
                for entry in chunk {
                    segment.names.push(Text::Latin1(entry.name.as_bytes())).unwrap();
                    segment.push_values(&Values { is_dir: false, size: 0, modified: 0, created: 0, attributes: 0,
                        identity: [0; 16] });
                }
                segments.push(Arc::new(segment));
            }
            let stored = started.elapsed();
            let index = name_index(&segments).unwrap();
            let indexed = started.elapsed();
            assert!(!has_duplicates(&segments, &index));
            let checked = started.elapsed();
            name_order(&segments, None).unwrap();
            let ordered = started.elapsed();
            eprintln!("store {:.1} ms; index {:.1} ms; duplicates {:.1} ms; order {:.1} ms",
                stored.as_secs_f64() * 1e3, (indexed - stored).as_secs_f64() * 1e3,
                (checked - indexed).as_secs_f64() * 1e3, (ordered - checked).as_secs_f64() * 1e3);
        }
    }
}
