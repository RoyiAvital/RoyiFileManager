//! Entry storage: fixed-capacity segments, immutable once published, so the
//! threads that read them never see a reallocation. Entry `e` lives in segment
//! `e >> SEG_SHIFT` at `e & (SEG - 1)`.

use crate::record::{filetime_ns, Record};
use crate::sort::Ordered;
use crate::table::Extra;
use crate::win::FILE_ATTRIBUTE_DIRECTORY;
use crate::Failure;
use std::sync::{Arc, OnceLock};

pub const SEG_SHIFT: usize = 12;
pub const SEG: usize = 1 << SEG_SHIFT;
const UTF16: u16 = 0x8000;
/// The longest text in UTF-16 units: the longest Windows path. A length takes 15 bits.
pub const MAX_UNITS: usize = 32767;
/// A size or modification time that is not known: `None` in Python. As a
/// creation time it reads back as 0 and never verifies an identity, since
/// two unknown times do not show that two files are the same.
pub const MISSING: i64 = i64::MIN;

/// The values stored for one entry, after link follow-up.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Values {
    pub is_dir: bool,
    /// Bytes, or MISSING.
    pub size: i64,
    /// Unix nanoseconds, or MISSING.
    pub modified: i64,
    /// Unix nanoseconds, or MISSING.
    pub created: i64,
    pub attributes: u32,
    pub identity: [u8; 16],
}

impl Values {
    /// An entry's own values, as its record reports them.
    #[inline]
    pub fn of(record: &Record<'_>) -> Values {
        Values {
            is_dir: record.attributes & FILE_ATTRIBUTE_DIRECTORY != 0,
            size: record.size,
            modified: filetime_ns(record.modified).unwrap_or(MISSING),
            created: filetime_ns(record.created).unwrap_or(MISSING),
            attributes: record.attributes,
            identity: *record.identity,
        }
    }
}

/// One stored text. A text is Latin-1 exactly when every UTF-16 unit is below
/// 256, so equal texts have equal bytes.
#[derive(Clone, Copy)]
pub enum Text<'a> {
    Latin1(&'a [u8]),
    Utf16(&'a [u8]),
}

impl Text<'_> {
    #[inline]
    pub fn same(&self, other: &Text<'_>) -> bool {
        match (self, other) {
            (Text::Latin1(a), Text::Latin1(b)) | (Text::Utf16(a), Text::Utf16(b)) => a == b,
            _ => false,
        }
    }

    /// Its length in UTF-16 units.
    #[inline]
    pub fn units(&self) -> usize {
        match self {
            Text::Latin1(bytes) => bytes.len(),
            Text::Utf16(bytes) => bytes.len() / 2,
        }
    }
}

/// Texts in one buffer: per text its start and its length in UTF-16 units,
/// with `UTF16` set when it is stored as UTF-16LE.
#[derive(Default)]
pub struct Texts {
    bytes: Vec<u8>,
    starts: Vec<u32>,
    meta: Vec<u16>,
}

impl Texts {
    pub fn with_capacity(count: usize, bytes: usize) -> Result<Texts, Failure> {
        let mut texts = Texts::default();
        reserve(&mut texts.bytes, bytes)?;
        reserve(&mut texts.starts, count)?;
        reserve(&mut texts.meta, count)?;
        Ok(texts)
    }

    #[inline]
    pub fn len(&self) -> usize {
        self.meta.len()
    }

    /// Appends a text of at most MAX_UNITS units. The buffer stays below 4 GiB.
    pub fn push(&mut self, text: Text<'_>) -> Result<(), Failure> {
        let (bytes, meta) = match text {
            Text::Latin1(bytes) => (bytes, bytes.len() as u16),
            Text::Utf16(bytes) => (bytes, (bytes.len() / 2) as u16 | UTF16),
        };
        let start = self.bytes.len();
        if start + bytes.len() > u32::MAX as usize {
            return Err(Failure::Memory);
        }
        self.bytes.try_reserve(bytes.len()).map_err(|_| Failure::Memory)?;
        self.starts.try_reserve(1).map_err(|_| Failure::Memory)?;
        self.meta.try_reserve(1).map_err(|_| Failure::Memory)?;
        self.bytes.extend_from_slice(bytes);
        self.starts.push(start as u32);
        self.meta.push(meta);
        Ok(())
    }

    /// Appends a record's UTF-16LE name, narrowed to Latin-1 when `latin1`.
    /// A name has at most `record::MAX_NAME_BYTES`, so its units fit the meta.
    pub fn push_record(&mut self, name: &[u8], latin1: bool) -> Result<(), Failure> {
        let start = self.bytes.len();
        let units = name.len() / 2;
        debug_assert!(units <= MAX_UNITS);
        let stored = if latin1 { units } else { name.len() };
        if self.bytes.capacity() - start < stored {
            self.bytes.try_reserve(stored.max(SEG * 16)).map_err(|_| Failure::Memory)?;
        }
        if latin1 {
            let target = &mut self.bytes.spare_capacity_mut()[..units];
            for (byte, pair) in target.iter_mut().zip(name.chunks_exact(2)) {
                byte.write(pair[0]);
            }
            // SAFETY: the `units` bytes after `start` were just written.
            unsafe { self.bytes.set_len(start + units) };
        } else {
            self.bytes.extend_from_slice(name);
        }
        self.starts.try_reserve(1).map_err(|_| Failure::Memory)?;
        self.meta.try_reserve(1).map_err(|_| Failure::Memory)?;
        self.starts.push(start as u32);
        self.meta.push(units as u16 | if latin1 { 0 } else { UTF16 });
        Ok(())
    }

    #[inline]
    pub fn get(&self, index: usize) -> Text<'_> {
        let start = self.starts[index] as usize;
        let meta = self.meta[index];
        let units = (meta & !UTF16) as usize;
        if meta & UTF16 == 0 {
            Text::Latin1(&self.bytes[start..start + units])
        } else {
            Text::Utf16(&self.bytes[start..start + 2 * units])
        }
    }

    /// Whether both hold the same texts: equal texts are stored alike.
    pub fn same(&self, other: &Texts) -> bool {
        self.meta == other.meta && self.bytes == other.bytes
    }

    pub fn shrink_to_fit(&mut self) {
        self.bytes.shrink_to_fit();
        self.starts.shrink_to_fit();
        self.meta.shrink_to_fit();
    }
}

#[derive(Default)]
pub struct Segment {
    pub names: Texts,
    pub is_dir: Vec<u8>,
    pub sizes: Vec<i64>,
    pub modified: Vec<i64>,
    pub created: Vec<i64>,
    pub attributes: Vec<u32>,
    pub identities: Vec<[u8; 16]>,
}

pub fn reserve<T>(vector: &mut Vec<T>, additional: usize) -> Result<(), Failure> {
    vector.try_reserve_exact(additional).map_err(|_| Failure::Memory)
}

impl Segment {
    pub fn new() -> Result<Segment, Failure> {
        Segment::with_capacity(SEG, SEG * 32)
    }

    pub fn with_capacity(entries: usize, name_bytes: usize) -> Result<Segment, Failure> {
        let mut segment = Segment { names: Texts::with_capacity(entries, name_bytes)?, ..Segment::default() };
        reserve(&mut segment.is_dir, entries)?;
        reserve(&mut segment.sizes, entries)?;
        reserve(&mut segment.modified, entries)?;
        reserve(&mut segment.created, entries)?;
        reserve(&mut segment.attributes, entries)?;
        reserve(&mut segment.identities, entries)?;
        Ok(segment)
    }

    /// Gives back the room a partial last segment did not use.
    pub fn shrink_to_fit(&mut self) {
        self.names.shrink_to_fit();
        self.is_dir.shrink_to_fit();
        self.sizes.shrink_to_fit();
        self.modified.shrink_to_fit();
        self.created.shrink_to_fit();
        self.attributes.shrink_to_fit();
        self.identities.shrink_to_fit();
    }

    #[inline]
    pub fn len(&self) -> usize {
        self.is_dir.len()
    }

    #[inline]
    pub fn is_full(&self) -> bool {
        self.len() == SEG
    }

    /// Appends an entry; the record supplies the name, `values` the rest.
    pub fn push(&mut self, record: &Record<'_>, values: &Values) -> Result<(), Failure> {
        self.names.push_record(record.name, record.latin1)?;
        self.push_values(values);
        Ok(())
    }

    /// Appends an entry's values after its name; `new` reserved room for SEG entries.
    #[inline]
    pub fn push_values(&mut self, values: &Values) {
        self.is_dir.push(values.is_dir as u8);
        self.sizes.push(values.size);
        self.modified.push(values.modified);
        self.created.push(values.created);
        self.attributes.push(values.attributes);
        self.identities.push(values.identity);
    }

    #[inline]
    pub fn name(&self, local: usize) -> Text<'_> {
        self.names.get(local)
    }

    #[inline]
    pub fn values(&self, local: usize) -> Values {
        Values {
            is_dir: self.is_dir[local] != 0,
            size: self.sizes[local],
            modified: self.modified[local],
            created: self.created[local],
            attributes: self.attributes[local],
            identity: self.identities[local],
        }
    }

    /// Whether entry `local` has exactly this record's name and these values.
    #[inline]
    pub fn equals(&self, local: usize, record: &Record<'_>, values: &Values) -> bool {
        if self.values(local) != *values {
            return false;
        }
        match self.name(local) {
            Text::Latin1(bytes) => record.latin1 && bytes.len() * 2 == record.name.len()
                && bytes.iter().zip(record.name.chunks_exact(2)).fold(true, |same, (a, pair)| same & (*a == pair[0])),
            Text::Utf16(bytes) => !record.latin1 && bytes == record.name,
        }
    }

    /// Whether both hold the same entries.
    pub fn same(&self, other: &Segment) -> bool {
        self.names.same(&other.names) && self.is_dir == other.is_dir && self.sizes == other.sizes
            && self.modified == other.modified && self.created == other.created
            && self.attributes == other.attributes && self.identities == other.identities
    }
}

/// A location's entries, attached to its `Listing`: filled by a scan or built
/// from Python columns, then immutable and shared.
pub struct Table {
    pub segments: Vec<Arc<Segment>>,
    pub count: usize,
    /// The folder's (volume serial, file ID) for a scanned table; None for a built one.
    pub scope: Option<(u64, [u8; 16])>,
    /// The Name order, by display name: `labels` when present, else the names.
    pub ordered: Ordered,
    pub labels: Option<Texts>,
    pub extras: Vec<Extra>,
    /// Entries by name hash, sorted; built on the first lookup (table.rs).
    pub index: OnceLock<Box<[(u64, u32)]>>,
}

impl Table {
    pub fn new(segments: Vec<Arc<Segment>>, scope: Option<(u64, [u8; 16])>, ordered: Ordered,
        labels: Option<Texts>, extras: Vec<Extra>) -> Table {
        let count = segments.iter().map(|segment| segment.len()).sum();
        Table { segments, count, scope, ordered, labels, extras, index: OnceLock::new() }
    }

    #[inline]
    pub fn segment(&self, entry: usize) -> (&Segment, usize) {
        (&self.segments[entry >> SEG_SHIFT], entry & (SEG - 1))
    }

    #[inline]
    pub fn name(&self, entry: usize) -> Text<'_> {
        let (segment, local) = self.segment(entry);
        segment.name(local)
    }

    #[inline]
    pub fn display_name(&self, entry: usize) -> Text<'_> {
        match &self.labels {
            Some(labels) => labels.get(entry),
            None => self.name(entry),
        }
    }

    #[inline]
    pub fn values(&self, entry: usize) -> Values {
        let (segment, local) = self.segment(entry);
        segment.values(local)
    }

    #[inline]
    pub fn attributes(&self, entry: usize) -> u32 {
        let (segment, local) = self.segment(entry);
        segment.attributes[local]
    }
}
