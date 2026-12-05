//! Queries on a table, without Python (Plan/FSPaneArch003.md): the Name order
//! of a built table, the sort by any field, filters, name lookup, equality and
//! reconciliation. python_table.rs converts arguments and results.

use crate::keys::Scratch;
use crate::pipeline::{append_key, threads};
use crate::segment::{Segment, Table, Text, Texts, MISSING, SEG, SEG_SHIFT};
use crate::sort::{Ordered, Sorter};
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

/// A hash of a text's stored bytes: equal texts hash alike.
pub fn hash_text(text: Text<'_>) -> u64 {
    const K: u64 = 0x517c_c1b7_2722_0a95;
    let (mut hash, bytes) = match text {
        Text::Latin1(bytes) => (0u64, bytes),
        Text::Utf16(bytes) => (1u64, bytes),
    };
    let mut words = bytes.chunks_exact(8);
    for word in &mut words {
        hash = (hash.rotate_left(5) ^ u64::from_le_bytes(word.try_into().unwrap())).wrapping_mul(K);
    }
    let mut tail = [0u8; 8];
    tail[..words.remainder().len()].copy_from_slice(words.remainder());
    hash = (hash.rotate_left(5) ^ u64::from_le_bytes(tail) ^ (bytes.len() as u64).rotate_right(8)).wrapping_mul(K);
    hash ^ hash >> 29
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
}

const UNKNOWN: [u8; 16] = [0; 16];

/// `fman.listing.reconcile` on tables: the old-to-new entry pairs that may
/// carry state across a refresh, or None when every entry keeps its index. A
/// pair needs a verifiable identity and the same creation time; the same name
/// is tried first, then an identity unique on both sides.
pub fn reconcile(previous: &Table, current: &Table) -> Result<Option<Vec<(u32, u32)>>, Failure> {
    let same_names = previous.count == current.count
        && previous.segments.iter().zip(&current.segments).all(|(a, b)| a.names.same(&b.names));
    if same_names && (0..previous.count).all(|entry| previous.identity(entry) == current.identity(entry)) {
        if (0..previous.count).all(|entry| previous.verifiable(entry)) {
            return Ok(None);
        }
        let mut result = vector(previous.count)?;
        result.extend((0..previous.count).filter(|&entry| previous.verifiable(entry))
            .map(|entry| (entry as u32, entry as u32)));
        return Ok(Some(result));
    }
    let mut result = vector(previous.count)?;
    let mut pending = Vec::new();
    for entry in 0..previous.count {
        if !previous.verifiable(entry) {
            continue;
        }
        let (identity, created) = previous.identity(entry);
        let name = previous.name(entry);
        let target = if same_names || (entry < current.count && current.name(entry).same(&name)) {
            Some(entry as u32)
        } else {
            current.find(name)?
        };
        match target {
            Some(target) if current.identity(target as usize) == (identity, created) => {
                result.push((entry as u32, target));
            }
            _ => {
                pending.try_reserve(1).map_err(|_| Failure::Memory)?;
                pending.push((entry as u32, identity, created));
            }
        }
    }
    if pending.is_empty() {
        return Ok(Some(result));
    }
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
    for (entry, identity, created) in pending {
        let position = slot(&needed, &identity).expect("every pending identity is needed");
        if let (_, 1, Some(Some(target))) = needed[position] {
            if current.identity(target as usize) == (identity, created) {
                result.push((entry, target));
            }
        }
    }
    Ok(Some(result))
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
        assert_eq!(reconcile(&previous, &current).unwrap(), Some(vec![(1, 0), (0, 1)]));
        // A replacement (other creation time) does not match.
        let replaced = table(&[with("first", 1, 6), with("second", 2, 5)], None, Vec::new());
        assert_eq!(reconcile(&previous, &replaced).unwrap(), Some(vec![(1, 1)]));
        // Unchanged with every identity known: None; with an unknown one, the known ones.
        assert_eq!(reconcile(&previous, &previous).unwrap(), None);
        let unknown = table(&[with("first", 0, 5), with("second", 2, 5)], None, Vec::new());
        assert_eq!(reconcile(&unknown, &unknown).unwrap(), Some(vec![(1, 1)]));
        // Hardlinks: an identity twice on one side is ambiguous.
        let links = table(&[with("first", 1, 5), with("alias", 1, 5)], None, Vec::new());
        let renamed = table(&[with("first", 1, 5), with("renamed", 1, 5)], None, Vec::new());
        assert_eq!(reconcile(&links, &renamed).unwrap(), Some(vec![(0, 0)]));
        // An unknown creation time verifies nothing, renamed or under the same name;
        // a known 0 still does.
        let unset = table(&[with("first", 1, MISSING)], None, Vec::new());
        for name in ["first", "replacement"] {
            let replacement = table(&[with(name, 1, MISSING)], None, Vec::new());
            assert_eq!(reconcile(&unset, &replacement).unwrap(), Some(vec![]));
        }
        let zero = table(&[with("first", 1, 0)], None, Vec::new());
        assert_eq!(reconcile(&zero, &table(&[with("renamed", 1, 0)], None, Vec::new())).unwrap(), Some(vec![(0, 0)]));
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
